package main

import (
	"archive/zip"
	"bytes"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

// extract unpacks the app (stored in the zip under "Lecture Miner/") into dest and returns how many files it wrote.
func extract(data []byte, dest string) (int, error) {
	r, err := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if err != nil {
		return 0, err
	}
	n := 0
	for _, f := range r.File {
		name := strings.TrimPrefix(filepath.ToSlash(f.Name), "Lecture Miner/")
		if name == "" || strings.HasSuffix(name, "/") {
			continue
		}
		p := filepath.Join(dest, filepath.FromSlash(name))
		rel, err := filepath.Rel(dest, p)
		if err != nil || strings.HasPrefix(rel, "..") || filepath.IsAbs(rel) {
			return n, fmt.Errorf("unsafe path in package: %s", f.Name)
		}
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			return n, err
		}
		in, err := f.Open()
		if err != nil {
			return n, err
		}
		out, err := os.Create(p)
		if err != nil {
			in.Close()
			return n, err
		}
		_, err = io.Copy(out, in)
		in.Close()
		if e := out.Close(); err == nil {
			err = e
		}
		if err != nil {
			return n, err
		}
		n++
	}
	return n, nil
}
