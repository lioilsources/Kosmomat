package harvest

import (
	"path/filepath"
	"testing"
)

func TestTriageRoundTrip(t *testing.T) {
	st, err := OpenStore(filepath.Join(t.TempDir(), "h.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	for _, r := range []Record{
		{Source: "arxiv", Arxiv: "2401.00001", Title: "Wide binaries", Abstract: "We test MOND.", Categories: []string{"astro-ph.GA"}},
		{Source: "arxiv", Arxiv: "2401.00002", Title: "No abstract"},
		{Source: "arxiv", Arxiv: "2401.00003", Title: "Retracted", Abstract: "x", Retracted: true},
		{Source: "arxiv", Arxiv: "2401.00004", Title: "Solar wind", Abstract: "Plasma."},
	} {
		if _, err := st.Upsert(r, "t"); err != nil {
			t.Fatal(err)
		}
	}
	ws, err := st.Untriaged("", 0)
	if err != nil || len(ws) != 2 || ws[0].Title != "Wide binaries" || ws[0].Categories[0] != "astro-ph.GA" {
		t.Fatalf("untriaged: %v %+v", err, ws)
	}
	nodes := map[string]bool{"theory.mond": true}
	bad := []Candidate{
		{Work: ws[0].Work, Kind: "maybe", Model: "m"},
		{Work: ws[0].Work, Kind: "update", Model: "m"},
		{Work: ws[0].Work, Kind: "update", NodeIDs: []string{"theory.nope"}, Model: "m"},
		{Work: ws[0].Work, Kind: "ignore"},
	}
	for _, c := range bad {
		if c.Check(nodes) == nil {
			t.Errorf("accepted %+v", c)
		}
	}
	c := Candidate{Work: ws[0].Work, Kind: "update", NodeIDs: []string{"theory.mond"}, Reason: "tests MOND", Model: "m/v1"}
	if err := c.Check(nodes); err != nil {
		t.Fatal(err)
	}
	if err := st.SaveCandidate(c, "t1"); err != nil {
		t.Fatal(err)
	}
	c.Reason = "again" // same model replaces, no duplicate
	if err := st.SaveCandidate(c, "t2"); err != nil {
		t.Fatal(err)
	}
	if ws, _ := st.Untriaged("m/v1", 0); len(ws) != 1 || ws[0].Title != "Solar wind" {
		t.Fatalf("after save, same model: %+v", ws)
	}
	if ws, _ := st.Untriaged("m/v2", 0); len(ws) != 2 {
		t.Fatalf("other model should see both: %+v", ws)
	}
	rows, err := st.Candidates("update")
	if err != nil || len(rows) != 1 || rows[0].Reason != "again" || rows[0].NodeIDs[0] != "theory.mond" || rows[0].Arxiv != "2401.00001" {
		t.Fatalf("candidates: %v %+v", err, rows)
	}
}
