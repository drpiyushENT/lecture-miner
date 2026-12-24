package main

import (
	"archive/zip"
	"bytes"
	"os"
	"path/filepath"
	"testing"
)

func TestExtract(t *testing.T) {
	data, err := os.ReadFile("app.zip")
	if err != nil {
		t.Fatal(err)
	}
	d := t.TempDir()
	n, err := extract(data, d)
	if err != nil || n < 25 {
		t.Fatal(n, err)
	}
	for _, f := range []string{"Start Lecture Miner.cmd", "setup_and_run.py", "miner/app.py", "miner/ui.html", "NOTICE.txt", "README.md"} {
		if s, err := os.Stat(filepath.Join(d, f)); err != nil || s.Size() == 0 {
			t.Fatal("missing", f)
		}
	}
	if n2, err := extract(data, d); err != nil || n2 != n { // installing over an older copy
		t.Fatal("reinstall", n2, err)
	}
	var b bytes.Buffer
	w := zip.NewWriter(&b)
	f, _ := w.Create("Lecture Miner/../../evil.txt")
	f.Write([]byte("x"))
	w.Close()
	if _, err := extract(b.Bytes(), t.TempDir()); err == nil {
		t.Fatal("unsafe path was accepted")
	}
}
