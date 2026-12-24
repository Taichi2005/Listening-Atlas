"""Create an isolated dashboard from explicitly selected Spotify ZIP archives."""
from pathlib import Path
from datetime import datetime
import json,sys,tempfile,os,re,stat,ctypes
from build_atlas import render

def create_profile(paths, destination):
    destination=Path(os.path.abspath(destination))
    # Validate before resolving: resolution would hide a junction/symlink in the selected output path.
    if os.name=="nt":
        if not re.fullmatch(r"[A-Za-z]:\\",destination.anchor) or ctypes.windll.kernel32.GetDriveTypeW(destination.anchor) not in (2,3,6):
            raise ValueError("Local profile storage required")
    for p in [*reversed(destination.parents),destination]:
        if p.is_symlink(): raise ValueError("Linked profile paths are not supported")
        try:
            if getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Reparse point in profile path")
        except FileNotFoundError: pass
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Destination must be a new profile directory")
    from zip_import import import_zips
    with tempfile.TemporaryDirectory(prefix=".atlas-import-"+destination.name+"-",dir=destination.parent) as td:
        work=Path(td)
        source=work/"input";source.mkdir()
        manifest=import_zips([Path(p) for p in paths],source)
        if not isinstance(manifest,dict) or not any(manifest.get(k) for k in ("account","technical","extended")):
            raise ValueError("No supported account or technical exports")
        for name in ("Spotify Account Data","Spotify Technical Log Information","Spotify Extended Streaming History"):
            (source/name).mkdir(exist_ok=True)
        kinds=[k for k in ("account","technical","extended") if manifest.get(k)]
        kind="both" if kinds==["account","technical"] else "+".join(kinds)
        names={"account":"アカウント情報","technical":"技術ログ","extended":"長期ストリーミング履歴"}
        label="＋".join(names[k] for k in ("account","extended","technical") if k in kinds)+" ZIP"
        page=render(source,inventory=manifest.get("technical_inventory"),profile={"label":label,"warnings":manifest.get("warnings",[])})
        result=work/"finished"; result.mkdir()
        (result/"dashboard.html").write_text(page,encoding="utf-8")
        # No account identifiers, original filenames, source paths, raw logs, or ZIP contents retained in a profile.
        (result/"kind.txt").write_text(kind,encoding="ascii")
        os.replace(result,destination)
    return manifest

def main():
    if len(sys.argv) not in (3,4,5):
        print("アカウント情報・長期ストリーミング履歴・技術ログのZIPは最大3つ選択してください。");return 2
    try:
        result=create_profile(sys.argv[2:],sys.argv[1])
        # Print safe fixed status only. An untrusted malformed ZIP must not echo paths or sensitive fields.
        print("インポートが完了しました。")
        return 0
    except Exception as e:
        # zip_import's domain error can provide a reviewed fixed explanation via a safe_message attribute.
        from zip_import import ImportZipError
        from technical import TechnicalLimitError
        message=str(e) if isinstance(e,(ImportZipError,TechnicalLimitError)) else None
        print(message if isinstance(message,str) and len(message)<400 else "インポートできませんでした。Spotifyの書き出しZIPの種類、破損、重複、サイズ制限、空き容量をご確認ください。既存のプロファイルは変更していません。")
        return 1
if __name__=="__main__":sys.exit(main())

