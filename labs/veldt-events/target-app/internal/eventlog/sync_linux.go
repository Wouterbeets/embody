//go:build linux

package eventlog

import (
	"errors"
	"os"
	"syscall"
)

func syncFile(f *os.File) error {
	if err := syscall.Fdatasync(int(f.Fd())); err != nil {
		if errors.Is(err, syscall.ENOSYS) || errors.Is(err, syscall.EINVAL) {
			return f.Sync()
		}
		return err
	}
	return nil
}
