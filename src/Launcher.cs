using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

static class Atlas {
 public static readonly string Home=AppDomain.CurrentDomain.BaseDirectory;
 public static string PrivateFile=Path.Combine(Home,"Listening Atlas.html");
 public static string ProfileRoot() {
   byte[] b=Encoding.UTF8.GetBytes(Path.GetFullPath(Home).TrimEnd('\\').ToUpperInvariant());
   string id;using(var sha=SHA256.Create())id=BitConverter.ToString(sha.ComputeHash(b)).Replace("-","").Substring(0,24);
   return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ListeningAtlasV2",id);
 }
 public static void SafeLocal(string path){
   string full=Path.GetFullPath(path);
   string anchor=Path.GetPathRoot(full);
   if(anchor.Length!=3||anchor[1]!=':'||new DriveInfo(anchor).DriveType==DriveType.Network)throw new IOException();
   var chain=new Stack<string>();
   for(string p=full;!String.IsNullOrEmpty(p);p=Path.GetDirectoryName(p)){chain.Push(p);if(p==anchor)break;}
   while(chain.Count>0){string p=chain.Pop();
     if((File.Exists(p)||Directory.Exists(p))&&(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new IOException();
   }
 }
 public static string FindEdge(){
   foreach(string p in new[]{Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)}) {
     string q=Path.Combine(p,"Microsoft","Edge","Application","msedge.exe");if(File.Exists(q))return q;
   }return null;
 }
 public static string Quote(string p) { // the selected paths cannot contain embedded quotes; preserve trailing slashes.
   if(p.Contains("\""))throw new ArgumentException();
   int n=0;while(n<p.Length&&p[p.Length-1-n]=='\\')n++;
   return "\""+p+new string('\\',n)+"\"";
 }
 internal static SingleInstance.Result Open(string page,string storage){return SingleInstance.Open(page,storage);}
 internal static string ReportFile(string id){
   if(id=="personal")return PrivateFile;
   Guid profile;if(!Guid.TryParseExact(id,"N",out profile))throw new ArgumentException();
   string path=Path.Combine(ProfileRoot(),"Profiles",id,"dashboard.html");SafeLocal(path);return path;
 }
 static void ScrubStage(string profile){
    try{
      string leaf=Path.GetFileName(profile);Guid id;
      if(!Guid.TryParseExact(leaf,"N",out id))return;
      string parent=Path.GetDirectoryName(profile);SafeLocal(parent);
      foreach(string d in Directory.GetDirectories(parent,".atlas-import-"+leaf+"-*")){
        if(Path.GetDirectoryName(d)!=parent)continue;
        SafeLocal(d);
        // Refuse linked objects; never traverse or touch other profiles.
        bool linked=false;
        var pending=new Stack<string>();pending.Push(d);
        while(pending.Count>0&&!linked){foreach(string f in Directory.GetFileSystemEntries(pending.Pop())){
          var flags=File.GetAttributes(f);if((flags&FileAttributes.ReparsePoint)!=0){linked=true;break;}
          if((flags&FileAttributes.Directory)!=0)pending.Push(f);
        }}
        if(!linked)Directory.Delete(d,true);
      }
    }catch{} // Never delete unrelated data after any error.
 }
 public static string Runtime=Path.Combine(Home,"runtime","python.exe");
 public static Tuple<int,string> Import(string profile,string[] zips) {
   if(!File.Exists(Runtime))return Tuple.Create(2,"同梱のruntimeフォルダーがありません。ZIP版をすべて展開してください。");
   string args="-I -X utf8 -B "+Quote(Path.Combine(Home,"import_profile.py"))+" "+Quote(profile);
   foreach(string p in zips)args+=" "+Quote(p);
   var si=new ProcessStartInfo(Runtime,args){WorkingDirectory=Home,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
   try{using(var p=Process.Start(si)){
    Task<string> output=p.StandardOutput.ReadToEndAsync(),err=p.StandardError.ReadToEndAsync();
    p.WaitForExit();Task.WaitAll(output,err);
    var msg=output.Result.Trim();
    return Tuple.Create(p.ExitCode,msg.Length>0&&msg.Length<400?msg:"インポートできませんでした。アーカイブの種類、破損、重複、容量を確認してください。");
   }}finally{ScrubStage(profile);}
 }
 [STAThread] public static int Main(string[] args) {
   try {
     if(args.Length==1&&args[0]=="--validate"){return File.Exists(Runtime)&&File.Exists(Path.Combine(Home,"import_profile.py"))&&File.Exists(Path.Combine(Home,"atlas.ico"))&&File.Exists(Path.Combine(Home,"atlas-icon.png"))?0:2;}
     if(args.Length==1&&args[0]=="--verify-icon"){return WindowIcon.Apply(SingleInstance.BrowserPath(ProfileRoot(),PrivateFile),false)?0:2;}
     if(args.Length==2&&args[0]=="--report-window-count"){var found=WindowIcon.Discover(SingleInstance.BrowserPath(ProfileRoot(),ReportFile(args[1])));return found.Reliable?found.Windows.Length:100;}
     WindowIcon.SetManagerIdentity();
     if(args.Length==1&&args[0]=="--personal"){return Open(PrivateFile,ProfileRoot()).Success?0:2;}
     if(args.Length==2&&args[0]=="--open-profile"){return Open(ReportFile(args[1]),ProfileRoot()).Success?0:2;}
     using(var manager=SingleInstance.ManagerGate(0)){
       if(!manager.Acquired){
         if(!SingleInstance.FocusManager(6000))MessageBox.Show("Listening Atlas は既に起動中です。起動画面が表示されるまでお待ちください。","Listening Atlas");
         return 0;
       }
       Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
       Application.Run(new AtlasForm());return 0;
     }
   }catch{MessageBox.Show("Listening Atlasを起動できませんでした。アプリをすべて展開したかと保存先の権限をご確認ください。","Listening Atlas");return 1;}
 }
}
class Item {
 public string Key,Label,File;
 public Item(string key,string label,string file){Key=key;Label=label;File=file;}
 public override string ToString(){return Label;}
}
class AtlasForm : Form {
 readonly string storage=Atlas.ProfileRoot();
 readonly ListBox list=new ListBox();
 readonly Button open=new Button(),add=new Button(),choose=new Button();
 readonly CheckBox same=new CheckBox();
 readonly Label status=new Label(),selected=new Label();
 readonly ComboBox theme=new ComboBox();
 string[] zips=new string[0]; bool busy=false;
 Color bg,panel,ink,muted;
 readonly List<Control> cards=new List<Control>();
 AtlasForm Self(){return this;}
 public AtlasForm(){
    Text="Listening Atlas  |  データとプロファイル";
    Icon=System.Drawing.Icon.ExtractAssociatedIcon(Path.Combine(Atlas.Home,"Listening Atlas.exe"));
    StartPosition=FormStartPosition.CenterScreen;Size=new Size(800,725);MinimumSize=new Size(620,620);Font=new Font("Yu Gothic UI",10);
    AutoScaleMode=AutoScaleMode.Dpi; AutoScroll=true;
    Atlas.SafeLocal(storage);Atlas.SafeLocal(Path.Combine(storage,"Profiles"));Directory.CreateDirectory(storage);Directory.CreateDirectory(Path.Combine(storage,"Profiles"));
    var layout=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(20),ColumnCount=1,RowCount=7};layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));Controls.Add(layout);
    layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.Percent,40));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.Percent,60));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
    var head=new FlowLayoutPanel{Dock=DockStyle.Fill,AutoSize=true,WrapContents=true,Padding=new Padding(0,0,0,8)};var title=LabelOf("Listening Atlas",22,true);title.Margin=new Padding(0,0,16,0);head.Controls.Add(title);
    theme.DropDownStyle=ComboBoxStyle.DropDownList;theme.FlatStyle=FlatStyle.Flat;theme.Items.AddRange(new object[]{"システム","ライト","ダーク"});theme.Width=120;theme.Margin=new Padding(4,9,4,0);head.Controls.Add(theme);layout.Controls.Add(head,0,0);
    layout.Controls.Add(LabelOf("ローカル分析プロファイル　｜　選んだレポートだけを表示",11,true),0,1);
    list.Dock=DockStyle.Fill;list.IntegralHeight=false;list.Margin=new Padding(0,5,0,8);layout.Controls.Add(list,0,2);
    open.Text="選択したレポートを開く →";open.Dock=DockStyle.Fill;open.Height=40;layout.Controls.Add(open,0,3);cards.Add(open);
    layout.Controls.Add(LabelOf("新しいSpotify ZIPから分析する",13,true),0,4);
    var importer=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=5,Padding=new Padding(0,6,0,4)};importer.RowStyles.Add(new RowStyle(SizeType.AutoSize));importer.RowStyles.Add(new RowStyle(SizeType.AutoSize));importer.RowStyles.Add(new RowStyle(SizeType.AutoSize));importer.RowStyles.Add(new RowStyle(SizeType.AutoSize));importer.RowStyles.Add(new RowStyle(SizeType.Percent,100));layout.Controls.Add(importer,0,5);
    var hint=LabelOf("Spotifyのアカウント情報・長期ストリーミング履歴・技術ログのZIPを解凍せず1〜3個選びます。1種類から分析でき、3種類すべてで最も詳しく見られます。別アカウントのデータは混ぜないでください。",10,false);hint.Dock=DockStyle.Fill;hint.MaximumSize=new Size(655,0);importer.Controls.Add(hint,0,0);
    var pick=new FlowLayoutPanel{Dock=DockStyle.Fill,AutoSize=true,WrapContents=true};choose.Text="ZIPを選択…";choose.AutoSize=true;choose.Height=34;pick.Controls.Add(choose);selected.AutoSize=true;selected.Margin=new Padding(10,8,0,0);pick.Controls.Add(selected);importer.Controls.Add(pick,0,1);
    same.Text="同じアカウントのデータだけを選択しました（ZIP内の複数種類も含む）";same.AutoSize=true;same.Dock=DockStyle.Fill;same.Enabled=false;importer.Controls.Add(same,0,2);
    add.Text="新規プロファイルにインポート";add.Dock=DockStyle.Fill;add.Height=42;add.Margin=new Padding(0,8,0,4);importer.Controls.Add(add,0,3);cards.Add(add);
    importer.Controls.Add(LabelOf("ZIPはローカルで読み込み、分析に必要なファイルのみ処理します。異なるアカウントを混ぜないでください。所有者一致をログから完全には確認できません。",9,false),0,4);
    status.AutoSize=true;status.Dock=DockStyle.Fill;layout.Controls.Add(status,0,6);
    choose.Click+=delegate{Pick();};same.CheckedChanged+=delegate{EnableButtons();};add.Click+=async delegate{await RunImport();};open.Click+=delegate{OpenSelected();};list.DoubleClick+=delegate{OpenSelected();};list.SelectedIndexChanged+=delegate{EnableButtons();};
    FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy){e.Cancel=true;}};
    theme.SelectedIndex=ReadTheme();theme.SelectedIndexChanged+=delegate{ApplyTheme();try{Atlas.SafeLocal(Path.Combine(storage,"manager-theme.txt"));File.WriteAllText(Path.Combine(storage,"manager-theme.txt"),theme.SelectedIndex.ToString());}catch{}};
    ApplyTheme();RefreshList(null);PickStatus();status.Text="端末内だけで動作します。分析レポートには個人の曲名などが含まれます。";
 }
 static Label LabelOf(string text,int size,bool bold){return new Label{Text=text,AutoSize=true,Font=new Font("Yu Gothic UI",size,bold?FontStyle.Bold:FontStyle.Regular),Margin=new Padding(0,4,0,6)};}
 int ReadTheme(){try{Atlas.SafeLocal(Path.Combine(storage,"manager-theme.txt"));int k=int.Parse(File.ReadAllText(Path.Combine(storage,"manager-theme.txt")));return k>=0&&k<=2?k:0;}catch{return 0;}}
 void ApplyTheme(){
   bool dark=theme.SelectedIndex==2;
   if(theme.SelectedIndex==0){try{dark=(int)Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize","AppsUseLightTheme",1)==0;}catch{}}
   bg=dark?Color.FromArgb(18,29,26):Color.FromArgb(244,246,238);panel=dark?Color.FromArgb(31,49,41):Color.White;ink=dark?Color.FromArgb(231,245,233):Color.FromArgb(24,54,43);muted=dark?Color.FromArgb(174,199,183):Color.FromArgb(60,91,70);
   BackColor=bg;ForeColor=ink;Colorize(this);
 }
 void Colorize(Control c){
   foreach(Control x in c.Controls){
     x.ForeColor=ink;x.BackColor=bg;
     if(x is ListBox||x is ComboBox){x.BackColor=panel;}
     if(x is Button){var b=(Button)x;b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderColor=muted;if(cards.Contains(b)){b.BackColor=Color.FromArgb(182,232,128);b.ForeColor=Color.FromArgb(16,48,28);}else{b.BackColor=panel;}}
     Colorize(x);
   }
 }
 void RefreshList(string want){
   if(want==null){try{Atlas.SafeLocal(Path.Combine(storage,"last.txt"));want=File.ReadAllText(Path.Combine(storage,"last.txt")).Trim();}catch{}}
   list.Items.Clear();
   if(File.Exists(Atlas.PrivateFile))list.Items.Add(new Item("personal","このPCの個人版レポート（ローカル集計）",Atlas.PrivateFile));
   foreach(string path in Directory.GetDirectories(Path.Combine(storage,"Profiles")).OrderByDescending(p=>Directory.GetCreationTime(p))){
     Guid id;if(!Guid.TryParseExact(Path.GetFileName(path),"N",out id))continue;
     try{Atlas.SafeLocal(path);Atlas.SafeLocal(Path.Combine(path,"dashboard.html"));Atlas.SafeLocal(Path.Combine(path,"kind.txt"));}catch{continue;}
     string file=Path.Combine(path,"dashboard.html");if(!File.Exists(file))continue;
     string kind="";try{kind=File.ReadAllText(Path.Combine(path,"kind.txt")).Trim();}catch{}
     string label=kind=="both"?"アカウント情報＋技術ログ":kind=="account"?"アカウント情報のみ":kind=="technical"?"技術ログのみ":kind=="extended"?"長期ストリーミング履歴":kind=="account+extended"?"アカウント情報＋長期履歴":kind=="technical+extended"?"技術ログ＋長期履歴":kind=="account+technical+extended"?"アカウント情報＋長期履歴＋技術ログ":"分析レポート";
     list.Items.Add(new Item(Path.GetFileName(path),"インポート "+Directory.GetCreationTime(path).ToString("yyyy-MM-dd HH:mm:ss")+"　"+label,file));
   }
   for(int i=0;i<list.Items.Count;i++)if(((Item)list.Items[i]).Key==want)list.SelectedIndex=i;
   if(list.Items.Count>0&&list.SelectedIndex<0)list.SelectedIndex=0;
   EnableButtons();
 }
 void Pick(){
   using(var dialog=new OpenFileDialog{Title="Spotifyアーカイブを1〜3個選択",Filter="ZIP アーカイブ (*.zip)|*.zip",Multiselect=true,CheckFileExists=true}){
     if(dialog.ShowDialog(this)!=DialogResult.OK)return;
     if(dialog.FileNames.Length>3){zips=new string[0];same.Checked=false;PickStatus();status.Text="ZIPは一度に3個まで選択してください。選択は解除されました。";return;}
     zips=dialog.FileNames;same.Checked=false;PickStatus();
   }
 }
 void PickStatus(){selected.Text=zips.Length==0?"未選択":zips.Length+" 個のZIPを選択済み";same.Enabled=!busy;EnableButtons();}
 void EnableButtons(){if(!busy)same.Enabled=true;open.Enabled=!busy&&list.SelectedItem is Item;add.Enabled=!busy&&zips.Length>=1&&same.Checked;choose.Enabled=!busy;list.Enabled=!busy;}
 async void OpenSelected(){
   if(busy)return;var item=list.SelectedItem as Item;if(item==null)return;
   busy=true;PickStatus();UseWaitCursor=true;status.Text="同じレポートが開いていないか確認中です。";
   try{
     var result=await Task.Run(()=>Atlas.Open(item.File,storage));
     if(result.Success){Atlas.SafeLocal(Path.Combine(storage,"last.txt"));File.WriteAllText(Path.Combine(storage,"last.txt"),item.Key);}
     status.Text=result.Message;
   }catch{status.Text="このレポートを開けませんでした。";}
   finally{busy=false;UseWaitCursor=false;PickStatus();}
 }
 async Task RunImport(){
   if(busy||zips.Length==0||!same.Checked)return;
   busy=true;PickStatus();status.Text="インポート・分析中です。長期履歴は件数によって時間がかかる場合があります。元ZIPと既存プロファイルは変更しません。";
   string id=Guid.NewGuid().ToString("N"),dest=Path.Combine(storage,"Profiles",id);
   string[] input=(string[])zips.Clone();
   try{
     var result=await Task.Run(()=>Atlas.Import(dest,input));
     busy=false;zips=new string[0];same.Checked=false;PickStatus();RefreshList(result.Item1==0?id:null);
     if(result.Item1==0){var current=list.SelectedItem as Item;if(current!=null&&current.Key==id){status.Text="インポートに成功しました。選択したレポートを開きます。";OpenSelected();}else{status.Text="分析は完了しましたが新しいプロフィールを取得できません。起動し直してください。";}}
     else status.Text=result.Item2;
   }catch{busy=false;PickStatus();status.Text="インポートできませんでした。既存データは維持しています。";}
 }
}

