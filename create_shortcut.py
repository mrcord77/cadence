"""Run this ONCE to create a desktop shortcut for Cadence.
Usage: python create_shortcut.py
"""
import os
import sys


def create_shortcut():
    try:
        import winshell
        from win32com.client import Dispatch
    except ImportError:
        print("Installing shortcut tools...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pywin32", "winshell"])
        import winshell
        from win32com.client import Dispatch

    desktop = winshell.desktop()
    shortcut_path = os.path.join(desktop, "Cadence.lnk")
    base = os.path.dirname(os.path.abspath(__file__))
    target = os.path.join(base, "start.pyw")
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")

    shell = Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(shortcut_path)
    shortcut.Targetpath = pythonw
    shortcut.Arguments = f'"{target}"'
    shortcut.WorkingDirectory = base
    shortcut.Description = "Cadence — craft, clone, create"
    shortcut.save()

    print(f"Shortcut created: {shortcut_path}")
    print("You can now launch Cadence from your desktop!")


def create_shortcut_simple():
    """Fallback — creates a .vbs launcher if pywin32 isn't available."""
    base = os.path.dirname(os.path.abspath(__file__))
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    vbs_path = os.path.join(desktop, "Cadence.vbs")
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    target = os.path.join(base, "start.pyw")

    vbs_content = f'CreateObject("WScript.Shell").Run """{pythonw}"" ""{target}""", 0, False\n'

    with open(vbs_path, "w") as f:
        f.write(vbs_content)

    print(f"Launcher created: {vbs_path}")
    print("Double-click 'Cadence' on your desktop to launch!")


if __name__ == "__main__":
    import subprocess
    try:
        create_shortcut()
    except Exception as e:
        print(f"Full shortcut failed ({e}), using simple launcher...")
        create_shortcut_simple()
