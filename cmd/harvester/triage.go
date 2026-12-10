package main

import (
	"bufio"
	"encoding/json"
	"flag"
	"fmt"
	"log/slog"
	"os"
	"path/filepath"
	"time"

	"github.com/lioilsources/kosmomat/internal/content"
	"github.com/lioilsources/kosmomat/internal/harvest"
)

// triageExport writes the works still waiting for triage and the node catalog
// for pipeline/triage.py.
func triageExport(args []string) error {
	fs := flag.NewFlagSet("triage-export", flag.ExitOnError)
	db := fs.String("db", filepath.Join("out", "harvest.sqlite"), "SQLite database")
	root := fs.String("content", "content", "content root")
	dir := fs.String("out", filepath.Join("out", "triage"), "output directory")
	model := fs.String("model", "", "skip works already triaged by this model/prompt (default: by any)")
	limit := fs.Int("limit", 0, "at most this many works (0 = all)")
	fs.Parse(args)

	c, err := content.Load(*root)
	if err != nil {
		return err
	}
	st, err := harvest.OpenStore(*db)
	if err != nil {
		return err
	}
	defer st.Close()
	works, err := st.Untriaged(*model, *limit)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(*dir, 0o755); err != nil {
		return err
	}
	cat, _ := json.MarshalIndent(harvest.Catalog(c), "", "  ")
	if err := os.WriteFile(filepath.Join(*dir, "nodes.json"), append(cat, '\n'), 0o644); err != nil {
		return err
	}
	f, err := os.Create(filepath.Join(*dir, "works.jsonl"))
	if err != nil {
		return err
	}
	enc := json.NewEncoder(f)
	for _, w := range works {
		if err := enc.Encode(w); err != nil {
			f.Close()
			return err
		}
	}
	if err := f.Close(); err != nil {
		return err
	}
	slog.Info("triage export", "works", len(works), "nodes", len(c.Nodes), "dir", *dir)
	return nil
}

// triageImport reads candidates.jsonl from pipeline/triage.py, validates each
// against the corpus and stores it. Invalid lines are reported and skipped.
func triageImport(args []string) error {
	fs := flag.NewFlagSet("triage-import", flag.ExitOnError)
	db := fs.String("db", filepath.Join("out", "harvest.sqlite"), "SQLite database")
	root := fs.String("content", "content", "content root")
	in := fs.String("in", filepath.Join("out", "triage", "candidates.jsonl"), "triage output")
	fs.Parse(args)

	c, err := content.Load(*root)
	if err != nil {
		return err
	}
	nodes := map[string]bool{}
	for id := range c.Nodes {
		nodes[id] = true
	}
	st, err := harvest.OpenStore(*db)
	if err != nil {
		return err
	}
	defer st.Close()
	f, err := os.Open(*in)
	if err != nil {
		return err
	}
	defer f.Close()
	now := time.Now().UTC().Format(time.RFC3339)
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	ok, bad := 0, 0
	for line := 1; sc.Scan(); line++ {
		if len(sc.Bytes()) == 0 {
			continue
		}
		var cand harvest.Candidate
		if err := json.Unmarshal(sc.Bytes(), &cand); err != nil {
			slog.Warn("skip", "line", line, "err", err)
			bad++
			continue
		}
		if err := cand.Check(nodes); err != nil {
			slog.Warn("skip", "line", line, "err", err)
			bad++
			continue
		}
		if err := st.SaveCandidate(cand, now); err != nil {
			return err
		}
		ok++
	}
	if err := sc.Err(); err != nil {
		return fmt.Errorf("read %s: %w", *in, err)
	}
	slog.Info("triage import", "saved", ok, "skipped", bad)
	return nil
}

// candidates prints stored triage verdicts.
func candidates(args []string) error {
	fs := flag.NewFlagSet("candidates", flag.ExitOnError)
	db := fs.String("db", filepath.Join("out", "harvest.sqlite"), "SQLite database")
	kind := fs.String("kind", "", "only update|new|ignore")
	asJSON := fs.Bool("json", false, "print JSON")
	works := fs.String("works", "", "write the works of the listed update/new candidates as JSONL here (input for pipeline/extract.py)")
	fs.Parse(args)
	st, err := harvest.OpenStore(*db)
	if err != nil {
		return err
	}
	defer st.Close()
	rows, err := st.Candidates(*kind)
	if err != nil {
		return err
	}
	if *works != "" {
		return writeCandidateWorks(st, rows, *works)
	}
	if *asJSON {
		b, _ := json.MarshalIndent(rows, "", "  ")
		fmt.Println(string(b))
		return nil
	}
	n := map[string]int{}
	for _, r := range rows {
		n[r.Kind]++
		if r.Kind == "ignore" {
			continue
		}
		id := r.Arxiv
		if id == "" {
			id = r.DOI
		}
		fmt.Printf("%-6s %-16s %v %s\n       %s\n", r.Kind, id, r.NodeIDs, r.Title, r.Reason)
	}
	fmt.Printf("\n%d candidates: %d update, %d new, %d ignore\n", len(rows), n["update"], n["new"], n["ignore"])
	return nil
}

func writeCandidateWorks(st *harvest.Store, rows []harvest.CandidateRow, path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	enc := json.NewEncoder(f)
	seen, n := map[int64]bool{}, 0
	for _, r := range rows {
		if r.Kind == "ignore" || seen[r.Work] {
			continue
		}
		seen[r.Work] = true
		w, err := st.Work(r.Work)
		if err != nil {
			f.Close()
			return err
		}
		if err := enc.Encode(w); err != nil {
			f.Close()
			return err
		}
		n++
	}
	if err := f.Close(); err != nil {
		return err
	}
	slog.Info("candidate works", "works", n, "file", path)
	return nil
}
