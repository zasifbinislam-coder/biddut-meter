# PyInstaller spec for the macOS app bundle. Build with ./build_mac.sh
from PyInstaller.utils.hooks import collect_all

from branding import APP_NAME, APP_VERSION

ctk_datas, ctk_binaries, ctk_hidden = collect_all("customtkinter")

a = Analysis(
    ['main.py'],
    datas=[('assets', 'assets')] + ctk_datas,
    binaries=ctk_binaries,
    hiddenimports=ctk_hidden + ['PIL._tkinter_finder'],
    excludes=['tkinter.test', 'unittest', 'pystray', 'plyer'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='BiddutMeter',
          console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='BiddutMeter')
app = BUNDLE(
    coll,
    name=APP_NAME + '.app',
    icon='assets/icon.png',          # converted to .icns by PyInstaller (Pillow)
    bundle_identifier='com.zasifbinislam.biddutmeter',
    version=APP_VERSION,
    info_plist={'NSHighResolutionCapable': True},
)
