using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal sealed class AtlasMutex : IDisposable {
 readonly Mutex gate; internal bool Acquired{get;private set;}
 internal AtlasMutex(string key,int waitMs){
   gate=new Mutex(false,"Local\\ListeningAtlas."+key);
   try{try{Acquired=gate.WaitOne(waitMs);}catch(AbandonedMutexException){Acquired=true;}}catch{gate.Dispose();throw;}
 }
 public void Dispose(){if(Acquired){try{gate.ReleaseMutex();}catch(ApplicationException){}Acquired=false;}gate.Dispose();}
}
internal static class SingleInstance {
 const uint FLASHW_TRAY=2, FLASHW_TIMERNOFG=12;
 [StructLayout(LayoutKind.Sequential)]struct FLASHWINFO {internal uint cbSize;internal IntPtr hwnd;internal uint dwFlags,uCount,dwTimeout;}
 [DllImport("user32.dll")]static extern bool IsWindow(IntPtr hwnd);
 [DllImport("user32.dll")]static extern bool IsIconic(IntPtr hwnd);
 [DllImport("user32.dll")]static extern bool ShowWindowAsync(IntPtr hwnd,int nCmdShow);
 [DllImport("user32.dll")]static extern bool SetForegroundWindow(IntPtr hwnd);
 [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
 [DllImport("user32.dll")]static extern bool FlashWindowEx(ref FLASHWINFO fi);
 internal static string Hash(string value){
   byte[] bytes=Encoding.UTF8.GetBytes(value.ToUpperInvariant());
   using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").Substring(0,32);
 }
 internal static string InstallKey{get{return Hash(Path.GetFullPath(Atlas.ProfileRoot()).TrimEnd('\\'));}}
 internal static string ReportKey(string page){return Hash(Path.GetFullPath(page).TrimEnd('\\'));}
 internal static string BrowserPath(string storage,string page){return Path.Combine(storage,"Browsers",ReportKey(page));}
 internal static AtlasMutex ManagerGate(int waitMs){return new AtlasMutex("Manager."+InstallKey,waitMs);}
 internal static bool Focus(IntPtr hwnd){
    if(hwnd==IntPtr.Zero||!IsWindow(hwnd))return false;
    if(IsIconic(hwnd))ShowWindowAsync(hwnd,9); // SW_RESTORE: only that verified app window.
    if(SetForegroundWindow(hwnd))return true;
    var info=new FLASHWINFO{cbSize=(uint)Marshal.SizeOf(typeof(FLASHWINFO)),hwnd=hwnd,dwFlags=FLASHW_TRAY|FLASHW_TIMERNOFG,uCount=3,dwTimeout=0};
    FlashWindowEx(ref info);return true; // Windows may deny foreground transfer; flash the matching taskbar item.
 }
 internal static bool FocusManager(int waitMs){
    var timer=Stopwatch.StartNew();
    do{
      foreach(var p in Process.GetProcessesByName("Listening Atlas")){
        using(p)try{
          if(p.Id==Process.GetCurrentProcess().Id)continue;
          if(!String.Equals(Path.GetFullPath(p.MainModule.FileName),Path.GetFullPath(Path.Combine(Atlas.Home,"Listening Atlas.exe")),StringComparison.OrdinalIgnoreCase))continue;
          if(p.MainWindowTitle!="Listening Atlas  |  データとプロファイル")continue;
          IntPtr hwnd=p.MainWindowHandle;uint owner;GetWindowThreadProcessId(hwnd,out owner);
          if(owner==(uint)p.Id&&Focus(hwnd))return true;
        }catch{}
      }
      Thread.Sleep(100);
    }while(timer.ElapsedMilliseconds<waitMs);
    return false;
 }
 internal sealed class Result {
    internal readonly bool Success;internal readonly string Message;
    internal Result(bool success,string message){Success=success;Message=message;}
 }
 static Result OK(string text){return new Result(true,text);}
 static Result Block(string text){return new Result(false,text);}
 static readonly TimeSpan PendingLifetime=TimeSpan.FromSeconds(35);
 static bool IsPending(string marker){
   if(!File.Exists(marker))return false;
   try{
     long ticks;
     if(Int64.TryParse(File.ReadAllText(marker),NumberStyles.None,CultureInfo.InvariantCulture,out ticks)){
       var age=DateTime.UtcNow-new DateTime(ticks,DateTimeKind.Utc);
       if(age>=TimeSpan.Zero&&age<PendingLifetime)return true;
     }
     var modified=DateTime.UtcNow-File.GetLastWriteTimeUtc(marker);
     return modified>=TimeSpan.Zero&&modified<PendingLifetime;
   }catch{return true;}
 }
 static void Clear(string marker){try{Atlas.SafeLocal(marker);if(File.Exists(marker))File.Delete(marker);}catch{}}
 internal static Result Open(string page,string storage){
    Atlas.SafeLocal(storage);Atlas.SafeLocal(page);
    if(!File.Exists(page))return Block("この分析レポートは見つかりません。");
    string key=ReportKey(page), browser=BrowserPath(storage,page), marker=Path.Combine(storage,"LaunchState",key+".pending");
    Atlas.SafeLocal(browser);Atlas.SafeLocal(marker);
    using(var gate=new AtlasMutex("Report."+InstallKey+"."+key,15000)){
      if(!gate.Acquired)return Block("同じレポートが起動処理中です。既存ウィンドウをお待ちください。");
      var old=WindowIcon.Discover(Path.Combine(storage,"Browser"));
      var current=WindowIcon.Discover(browser);
      if(!current.Reliable||!old.Reliable)return Block("既存ウィンドウの確認に失敗しました。多重起動を避けるため追加起動していません。");
      if(current.Windows.Length>0){
        foreach(var h in current.Windows)if(current.StillOwned(h)&&Focus(h)){if(!WindowIcon.Apply(browser,false))WindowIcon.Apply(browser,true);Clear(marker);return OK("同じレポートは既に開いています。既存ウィンドウを表示しました。");}
        return Block("既存ウィンドウを確認しました。重複を避けるため追加起動していません。");
      }
      if(old.Windows.Length>0)return Block("旧版のレポート画面が残っています。旧版のListening Atlas画面を通常終了してから開いてください。別の画面は閉じません。");
      if(IsPending(marker))return Block("同じレポートが起動処理中です。しばらく待ってから再度お試しください。");
      string edge=Atlas.FindEdge();
      if(edge==null)return Block("Microsoft Edge が見つかりません。重複防止付き表示にはEdgeが必要です。HTMLは手動で開けます。");
      Directory.CreateDirectory(Path.GetDirectoryName(marker));
      Atlas.SafeLocal(marker);
      File.WriteAllText(marker,DateTime.UtcNow.Ticks.ToString(CultureInfo.InvariantCulture));
      try{
        string uri=new Uri(page).AbsoluteUri;
        var cmd="--no-first-run --disable-first-run-ui --no-default-browser-check --disable-background-networking --disable-sync --disable-component-update --disable-features=msEdgeSidebarV2 --user-data-dir="+Atlas.Quote(browser)+" --app="+Atlas.Quote(uri);
        using(var child=Process.Start(new ProcessStartInfo(edge,cmd){UseShellExecute=false})){
          if(child==null){Clear(marker);return Block("レポートを起動できませんでした。");}
        }
      }catch{Clear(marker);throw;}
      // Hold the per-report mutex across asynchronous Edge startup. No additional app requests while waiting.
      var timer=Stopwatch.StartNew();
      while(timer.ElapsedMilliseconds<12000){
        var scan=WindowIcon.Discover(browser);
        if(!scan.Reliable)break;
        if(scan.Windows.Length>0){
          // A given report uses its own browser directory; its taskbar identity and icon remain distinct.
          WindowIcon.AfterLaunch(browser);
          Clear(marker);
          return OK("レポートを開きました。");
        }
        Thread.Sleep(200);
      }
      // If Edge is slow, leave a bounded pending marker across launcher exits and crashes.
      // A later exact-window match or expired marker allows normal recovery; no foreign process is terminated.
      return Block("レポートを起動処理中です。画面の表示をお待ちください。重複起動は行いません。");
    }
 }
}

