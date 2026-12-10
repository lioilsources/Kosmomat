package harvest

import (
	"encoding/json"
	"fmt"
	"slices"
	"strings"

	"github.com/lioilsources/kosmomat/internal/content"
)

// TriageWork is one works_raw row handed to the triage step (pipeline/triage.py).
type TriageWork struct {
	Work       int64    `json:"work"`
	DOI        string   `json:"doi,omitempty"`
	Arxiv      string   `json:"arxiv,omitempty"`
	Title      string   `json:"title"`
	Year       int      `json:"year"`
	Categories []string `json:"categories,omitempty"`
	Abstract   string   `json:"abstract"`
}

// CatalogNode is one existing node as triage sees it.
type CatalogNode struct {
	ID      string `json:"id"`
	Type    string `json:"type"`
	Status  string `json:"status,omitempty"`
	Title   string `json:"title"`
	Summary string `json:"summary"`
}

// Catalog lists the corpus nodes in English, sorted by id.
func Catalog(c *content.Corpus) []CatalogNode {
	var out []CatalogNode
	for _, id := range c.NodeIDs() {
		n := c.Nodes[id]
		out = append(out, CatalogNode{ID: n.ID, Type: n.Type, Status: n.Status,
			Title: n.Title["en"], Summary: n.Summary["en"]})
	}
	return out
}

// Untriaged returns works with an abstract that have no candidate row for
// model yet (model "" = no candidate row at all), oldest first.
func (s *Store) Untriaged(model string, limit int) ([]TriageWork, error) {
	q := `SELECT id, COALESCE(doi,''), COALESCE(arxiv,''), title, year, categories, abstract
		FROM works_raw w
		WHERE abstract != '' AND retracted = 0
		  AND NOT EXISTS (SELECT 1 FROM candidates c WHERE c.work_id = w.id AND (? = '' OR c.model = ?))
		ORDER BY id`
	args := []any{model, model}
	if limit > 0 {
		q += ` LIMIT ?`
		args = append(args, limit)
	}
	rows, err := s.db.Query(q, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []TriageWork
	for rows.Next() {
		var w TriageWork
		var cats string
		if err := rows.Scan(&w.Work, &w.DOI, &w.Arxiv, &w.Title, &w.Year, &cats, &w.Abstract); err != nil {
			return nil, err
		}
		w.Categories = strings.Fields(cats)
		out = append(out, w)
	}
	return out, rows.Err()
}

// Candidate is one triage verdict (plan §9: candidate {work, node_ids[], kind, reason}).
type Candidate struct {
	Work    int64    `json:"work"`
	Kind    string   `json:"kind"`
	NodeIDs []string `json:"node_ids"`
	Reason  string   `json:"reason"`
	Model   string   `json:"model"`
}

// Check validates a candidate against the catalog: the kind must be known,
// node ids must exist, and "update" needs at least one node.
func (c Candidate) Check(nodes map[string]bool) error {
	if !slices.Contains([]string{"update", "new", "ignore"}, c.Kind) {
		return fmt.Errorf("work %d: kind %q", c.Work, c.Kind)
	}
	if c.Model == "" {
		return fmt.Errorf("work %d: no model", c.Work)
	}
	for _, id := range c.NodeIDs {
		if !nodes[id] {
			return fmt.Errorf("work %d: unknown node %q", c.Work, id)
		}
	}
	if c.Kind == "update" && len(c.NodeIDs) == 0 {
		return fmt.Errorf("work %d: update without nodes", c.Work)
	}
	return nil
}

// SaveCandidate stores c, replacing an earlier verdict of the same model.
func (s *Store) SaveCandidate(c Candidate, now string) error {
	ids, _ := json.Marshal(append([]string{}, c.NodeIDs...))
	_, err := s.db.Exec(`INSERT INTO candidates (work_id, kind, node_ids, reason, model, created)
		VALUES (?,?,?,?,?,?)
		ON CONFLICT (work_id, model) DO UPDATE SET kind = excluded.kind, node_ids = excluded.node_ids,
			reason = excluded.reason, created = excluded.created`,
		c.Work, c.Kind, string(ids), c.Reason, c.Model, now)
	if err != nil {
		return fmt.Errorf("candidate work %d: %w", c.Work, err)
	}
	return nil
}

// CandidateRow is a candidate joined with its work, for listing.
type CandidateRow struct {
	Candidate
	Title string `json:"title"`
	Year  int    `json:"year"`
	DOI   string `json:"doi,omitempty"`
	Arxiv string `json:"arxiv,omitempty"`
}

// Candidates lists stored candidates, optionally only of one kind.
func (s *Store) Candidates(kind string) ([]CandidateRow, error) {
	rows, err := s.db.Query(`SELECT c.work_id, c.kind, c.node_ids, c.reason, c.model, w.title, w.year,
			COALESCE(w.doi,''), COALESCE(w.arxiv,'')
		FROM candidates c JOIN works_raw w ON w.id = c.work_id
		WHERE ? = '' OR c.kind = ?
		ORDER BY c.kind, c.work_id`, kind, kind)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []CandidateRow
	for rows.Next() {
		var r CandidateRow
		var ids string
		if err := rows.Scan(&r.Work, &r.Kind, &ids, &r.Reason, &r.Model, &r.Title, &r.Year, &r.DOI, &r.Arxiv); err != nil {
			return nil, err
		}
		_ = json.Unmarshal([]byte(ids), &r.NodeIDs)
		out = append(out, r)
	}
	return out, rows.Err()
}

// Work returns one works_raw row in the triage shape.
func (s *Store) Work(id int64) (TriageWork, error) {
	var w TriageWork
	var cats string
	err := s.db.QueryRow(`SELECT id, COALESCE(doi,''), COALESCE(arxiv,''), title, year, categories, abstract
		FROM works_raw WHERE id = ?`, id).Scan(&w.Work, &w.DOI, &w.Arxiv, &w.Title, &w.Year, &cats, &w.Abstract)
	if err != nil {
		return w, fmt.Errorf("work %d: %w", id, err)
	}
	w.Categories = strings.Fields(cats)
	return w, nil
}
