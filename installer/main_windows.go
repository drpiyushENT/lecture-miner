package main

import (
	_ "embed"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"unsafe"
)

//go:embed app.zip
var app []byte

const version = "1.0"
const key = `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\LectureMiner`

func box(text string, flags uintptr) int {
	t, _ := syscall.UTF16PtrFromString(text)
	c, _ := syscall.UTF16PtrFromString("Lecture Miner " + version + " Setup")
	r, _, _ := syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(c)), flags)
	return int(r)
}

func run(name string, args ...string) error {
	c := exec.Command(name, args...)
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	return c.Run()
}

const uninstall = "@echo off\r\ntitle Remove Lecture Miner\r\necho This removes the Lecture Miner program and its speech engine.\r\necho Your lecture library in \"%USERPROFILE%\\Lecture Miner Library\" is kept.\r\necho Close Lecture Miner first. Press a key to continue, or close this window to cancel.\r\npause >nul\r\ndel \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Lecture Miner.lnk\" 2>nul\r\ndel \"%USERPROFILE%\\Desktop\\Lecture Miner.lnk\" 2>nul\r\nrmdir /s /q \"%LOCALAPPDATA%\\LectureMiner\" 2>nul\r\nreg delete \"" + key + "\" /f >nul 2>nul\r\ncd /d \"%TEMP%\"\r\nstart \"\" /b cmd /c \"timeout /t 2 >nul & rmdir /s /q \"%LOCALAPPDATA%\\Programs\\Lecture Miner\"\"\r\n"

func main() {
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		box("This Windows account has no local application folder, so Setup cannot continue.", 0x10)
		return
	}
	dir := filepath.Join(base, "Programs", "Lecture Miner")
	if box("Install Lecture Miner "+version+" for this Windows account?\n\nIt will be placed in:\n"+dir+"\n\nGood to know:\n• Early version. A study aid, not a medical device.\n• Needs Python 3.10 or newer. If it is missing, the first start offers to install it.\n• The first start downloads the speech engine and model (several hundred MB).\n• Close any Lecture Miner that is already running before you continue.", 0x24) != 6 {
		return
	}
	n, err := extract(app, dir)
	if err != nil {
		box("Setup could not write the program files.\n\n"+err.Error()+"\n\nIf Lecture Miner is running, close it and run Setup again.", 0x10)
		return
	}
	os.WriteFile(filepath.Join(dir, "Uninstall Lecture Miner.cmd"), []byte(uninstall), 0o644)
	ps := `$w=New-Object -ComObject WScript.Shell; foreach($p in @([Environment]::GetFolderPath('Programs'),[Environment]::GetFolderPath('Desktop'))){ $s=$w.CreateShortcut((Join-Path $p 'Lecture Miner.lnk')); $s.TargetPath=(Join-Path $env:LM_DIR 'Start Lecture Miner.cmd'); $s.WorkingDirectory=$env:LM_DIR; $s.Description='Lecture Miner'; $s.Save() }`
	os.Setenv("LM_DIR", dir)
	short := run("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps)
	for _, kv := range [][2]string{{"DisplayName", "Lecture Miner"}, {"DisplayVersion", version}, {"Publisher", "Dr Piyush"}, {"InstallLocation", dir}, {"UninstallString", `cmd /c "` + filepath.Join(dir, "Uninstall Lecture Miner.cmd") + `"`}} {
		run("reg", "add", key, "/v", kv[0], "/t", "REG_SZ", "/d", kv[1], "/f")
	}
	run("reg", "add", key, "/v", "NoModify", "/t", "REG_DWORD", "/d", "1", "/f")
	msg := "Lecture Miner is installed.\n\n"
	if short == nil {
		msg += "Shortcuts were added to the Start menu and the Desktop.\n\n"
	} else {
		msg += "Shortcuts could not be made. Start it from:\n" + filepath.Join(dir, "Start Lecture Miner.cmd") + "\n\n"
	}
	_ = n
	if box(msg+"Start it now?", 0x24) == 6 {
		c := exec.Command("cmd", "/c", "start", "", filepath.Join(dir, "Start Lecture Miner.cmd"))
		c.Dir = dir
		c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
		c.Start()
	}
}
