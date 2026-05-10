# PyInstaller spec for Biddut Meter
# Builds a one-folder Windows app with bundled LHM DLLs and assets.
# Run as admin (UAC) so LibreHardwareMonitor can read CPU RAPL MSRs.

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

hidden = []
hidden += collect_submodules("customtkinter")
hidden += collect_submodules("plyer")
hidden += collect_submodules("pystray")

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('assets', 'assets'),
        ('lib', 'lib'),
    ],
    hiddenimports=hidden + [
        'pynvml',
        'wmi',
        'win32com',
        'win32com.client',
        'pythoncom',
        'plyer.platforms.win.notification',
        'plyer.platforms.win',
        'pystray._win32',
        'PIL._tkinter_finder',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter.test', 'unittest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BiddutMeter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=True,                 # request UAC elevation for RAPL MSR access
    icon='assets/icon.ico',
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='BiddutMeter',
)
