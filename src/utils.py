import sys
import os
import winreg

def set_startup(enable=True):
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    app_name = "DesktopMemo"
    
    # Check if running as compiled exe or script
    if getattr(sys, 'frozen', False):
        cmd = f'"{sys.executable}"'
    else:
        # Running as script
        # Try to find pythonw.exe to run without console
        python_exe = sys.executable.replace("python.exe", "pythonw.exe")
        if not os.path.exists(python_exe):
            python_exe = sys.executable
            
        script_path = os.path.abspath(sys.argv[0])
        # Ensure working directory is set correctly? 
        # For startup, it's better to just point to the script.
        # But relative paths in script might fail if CWD is not set.
        # We'll assume the script handles path resolution relative to __file__.
        cmd = f'"{python_exe}" "{script_path}"'

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
        if enable:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, app_name)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
        return True
    except Exception as e:
        print(f"Error setting startup: {e}")
        return False

def check_startup():
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    app_name = "DesktopMemo"
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ)
        winreg.QueryValueEx(key, app_name)
        winreg.CloseKey(key)
        return True
    except FileNotFoundError:
        return False
    except Exception:
        return False
