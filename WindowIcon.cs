using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

internal static class WindowIcon {
 const uint WM_SETICON=0x0080, ICON_SMALL=0, ICON_BIG=1, IMAGE_ICON=1, LR_LOADFROMFILE=0x10;
 const uint SMTO_ABORTIFHUNG=0x2;
 const int VT_LPWSTR=31;
 static IntPtr largeIcon=IntPtr.Zero,smallIcon=IntPtr.Zero;
 static string ManagerId { get { return "ListeningAtlas.Local."+Path.GetFileName(Atlas.ProfileRoot())+".Manager"; } }
 static string ReportId(string profile) { return "ListeningAtlas.Local."+Path.GetFileName(Atlas.ProfileRoot())+".Report."+SingleInstance.Hash(Path.GetFullPath(profile)); }
 static string Exe { get{return Path.Combine(Atlas.Home,"Listening Atlas.exe");} }
 static string IconResource{get{return Exe+",0";}}
 [StructLayout(LayoutKind.Sequential)] struct PROPERTYKEY{
    internal Guid fmtid;internal uint pid;
    internal PROPERTYKEY(uint value){fmtid=new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");pid=value;}
 }
 // Native PROPVARIANT contains its discriminant and union. 24 bytes accommodates x64 union members.
 [StructLayout(LayoutKind.Explicit,Size=24)] struct PROPVARIANT{
    [FieldOffset(0)]internal ushort vt;
    [FieldOffset(8)]internal IntPtr ptr;
 }
 [ComImport,InterfaceType(ComInterfaceType.InterfaceIsIUnknown),Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
 interface IPropertyStore {
    [PreserveSig]int GetCount(out uint cProps);
    [PreserveSig]int GetAt(uint iProp,out PROPERTYKEY pkey);
    [PreserveSig]int GetValue(ref PROPERTYKEY key,out PROPVARIANT pv);
    [PreserveSig]int SetValue(ref PROPERTYKEY key,ref PROPVARIANT pv);
    [PreserveSig]int Commit();
 }
 [DllImport("shell32.dll")]static extern int SetCurrentProcessExplicitAppUserModelID([MarshalAs(UnmanagedType.LPWStr)]string appID);
 [DllImport("shell32.dll")]static extern int SHGetPropertyStoreForWindow(IntPtr hwnd,ref Guid riid,[MarshalAs(UnmanagedType.Interface)]out IPropertyStore store);
 [DllImport("ole32.dll")]static extern int PropVariantClear(ref PROPVARIANT pv);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern IntPtr LoadImage(IntPtr instance,string name,uint type,int cx,int cy,uint flags);
 [DllImport("user32.dll")]static extern IntPtr SendMessageTimeout(IntPtr hwnd,uint msg,IntPtr p1,IntPtr p2,uint flags,uint timeout,out IntPtr result);
 [DllImport("user32.dll")]static extern bool EnumWindows(EnumProc fn,IntPtr arg);
 delegate bool EnumProc(IntPtr hwnd,IntPtr arg);
 [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int GetWindowText(IntPtr hwnd,StringBuilder s,int max);
 [DllImport("shell32.dll",CharSet=CharSet.Unicode)]static extern IntPtr CommandLineToArgvW(string cmd,out int count);
 [DllImport("kernel32.dll")]static extern IntPtr LocalFree(IntPtr mem);
 static string[] Args(string cmd){
   int count;var p=CommandLineToArgvW(cmd,out count);if(p==IntPtr.Zero)return new string[0];
   try{var a=new string[count];for(int i=0;i<count;i++)a[i]=Marshal.PtrToStringUni(Marshal.ReadIntPtr(p,i*IntPtr.Size));return a;}finally{LocalFree(p);}
 }
 public static void SetManagerIdentity(){try{SetCurrentProcessExplicitAppUserModelID(ManagerId);}catch{}}
 internal sealed class Snapshot {
   internal readonly bool Reliable;internal readonly IntPtr[] Windows;readonly Dictionary<IntPtr,uint> owners;
   internal Snapshot(bool reliable,IntPtr[] windows,Dictionary<IntPtr,uint> map=null){Reliable=reliable;Windows=windows;owners=map??new Dictionary<IntPtr,uint>();}
   internal bool StillOwned(IntPtr hwnd){uint pid,expected;GetWindowThreadProcessId(hwnd,out pid);return owners.TryGetValue(hwnd,out expected)&&pid!=0&&pid==expected;}

 }
 internal static Snapshot Discover(string profile){
   // Do not touch other Edge installations or ordinary browsing windows.
   var ownPids=new HashSet<uint>();
   string expected="--user-data-dir="+Path.GetFullPath(profile).TrimEnd('\\');
   try{
    using(var query=new ManagementObjectSearcher("SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='msedge.exe' AND CommandLine LIKE '%ListeningAtlasV2%Browser%'"))
    using(var rows=query.Get()){
      foreach(ManagementObject row in rows)using(row){
        var cmd=row["CommandLine"] as string;
        if(cmd!=null&&Args(cmd).Any(x=>String.Equals(x.TrimEnd('\\'),expected,StringComparison.OrdinalIgnoreCase)))ownPids.Add(Convert.ToUInt32(row["ProcessId"]));
      }
    }
   }catch{return new Snapshot(false,new IntPtr[0]);}
   var windows=new List<IntPtr>();var owners=new Dictionary<IntPtr,uint>();
   bool enumerated=EnumWindows(delegate(IntPtr hwnd,IntPtr arg){
      uint pid;GetWindowThreadProcessId(hwnd,out pid);
      if(ownPids.Contains(pid)){
        var title=new StringBuilder(256);GetWindowText(hwnd,title,title.Capacity);
        if(title.ToString().StartsWith("Listening Atlas | Spotify ",StringComparison.Ordinal)){windows.Add(hwnd);owners[hwnd]=pid;}
      }return true;
   },IntPtr.Zero);
   return new Snapshot(enumerated,windows.ToArray(),owners);
 }
 static bool Put(IPropertyStore store,uint n,string value){
    var key=new PROPERTYKEY(n);var pv=new PROPVARIANT{vt=VT_LPWSTR,ptr=Marshal.StringToCoTaskMemUni(value)};
    try{return store.SetValue(ref key,ref pv)==0;}finally{PropVariantClear(ref pv);}
 }
 static string Get(IPropertyStore store,uint n){
    var key=new PROPERTYKEY(n);PROPVARIANT pv;
    if(store.GetValue(ref key,out pv)!=0)return "";
    try{return pv.vt==VT_LPWSTR&&pv.ptr!=IntPtr.Zero?Marshal.PtrToStringUni(pv.ptr):"";}finally{PropVariantClear(ref pv);}
 }
 static bool Identity(IntPtr hwnd,string profile,bool change){
    IPropertyStore store;var id=typeof(IPropertyStore).GUID;
    if(SHGetPropertyStoreForWindow(hwnd,ref id,out store)!=0||store==null)return false;
    try{
      if(change){
        // Local window properties only, no pinning, registry mutation, or other app changes.
        Put(store,2,Atlas.Quote(Exe));Put(store,3,IconResource);Put(store,4,"Listening Atlas");Put(store,5,ReportId(profile));
        store.Commit();
      }
      return Get(store,3)==IconResource&&Get(store,5)==ReportId(profile);
    }finally{Marshal.ReleaseComObject(store);}
 }
 public static bool Apply(string profile,bool change){
   try{
     var snapshot=Discover(profile);var own=snapshot.Windows;if(!snapshot.Reliable||own.Length==0)return false;
     bool ok=true;
     if(change){var icon=Path.Combine(Atlas.Home,"atlas.ico");if(largeIcon==IntPtr.Zero)largeIcon=LoadImage(IntPtr.Zero,icon,IMAGE_ICON,32,32,LR_LOADFROMFILE);if(smallIcon==IntPtr.Zero)smallIcon=LoadImage(IntPtr.Zero,icon,IMAGE_ICON,16,16,LR_LOADFROMFILE);}
     foreach(var hwnd in own){
       if(!snapshot.StillOwned(hwnd)){ok=false;continue;}
       if(change){
         IntPtr prev;
         if(largeIcon!=IntPtr.Zero)SendMessageTimeout(hwnd,WM_SETICON,new IntPtr(ICON_BIG),largeIcon,SMTO_ABORTIFHUNG,250,out prev);
         if(smallIcon!=IntPtr.Zero)SendMessageTimeout(hwnd,WM_SETICON,new IntPtr(ICON_SMALL),smallIcon,SMTO_ABORTIFHUNG,250,out prev);
       }
       ok=Identity(hwnd,profile,change)&&ok;
     }
     // The icon handles remain available to the window while the launcher is alive; the taskbar also
     // has a durable native resource path, and the independently embedded document favicon is the fallback.
     return ok;
   }catch{return false;}
 }
 public static void AfterLaunch(string profile){
   // A bounded, best-effort update; don't block normal application use or fail opening a report.
   // Edge can first expose an old window and only later finish creating the new one. Keep the
   // bounded retry active across navigation/title creation instead of stopping at the first old window.
   for(int i=0;i<10;i++){Apply(profile,true);Thread.Sleep(350);}
   Apply(profile,true);
 }
}

