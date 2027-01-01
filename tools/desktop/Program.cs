using System.Net.Http;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Diagnostics;
using System.Text.Json;
using System.IO.Compression;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
internal static class Program {
 [STAThread] static void Main(string[] args) {
  ApplicationConfiguration.Initialize();
  if((args.Length==1||args.Length==2)&&args[0]=="--choose-workspace"){
   try{
    using var owner=new Form{Text="KesslurClothTool · Workspace",StartPosition=FormStartPosition.CenterScreen,ClientSize=new Size(460,100),FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false};
    owner.Controls.Add(new Label{Text="Choose a folder for imports, caches and temporary files.",Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter});
    owner.Shown+=(_,_)=>owner.BeginInvoke(() => {
     try{
      using var picker=new FolderBrowserDialog{Description="Choose a workspace folder",UseDescriptionForTitle=true,ShowNewFolderButton=true};
      if(args.Length==2&&Directory.Exists(args[1]))picker.SelectedPath=args[1];
      if(picker.ShowDialog(owner)==DialogResult.OK){
       var bytes=Encoding.UTF8.GetBytes(picker.SelectedPath);
       using var output=Console.OpenStandardOutput();
       output.Write(bytes);
      }
     }catch(Exception error){
      MessageBox.Show(owner,error.Message,"Could not choose a workspace",MessageBoxButtons.OK,MessageBoxIcon.Error);
      Environment.ExitCode=1;
     }finally{owner.Close();}
    });
    Application.Run(owner);
   }catch(Exception error){
    MessageBox.Show("Could not open the workspace picker. "+error.Message,"KesslurClothTool",MessageBoxButtons.OK,MessageBoxIcon.Error);
    Environment.ExitCode=1;
   }
   return;
  }
  try { if(args.Length<2||!Uri.TryCreate(args[0],UriKind.Absolute,out var uri)||uri.Host!="127.0.0.1"||uri.Scheme!="http")throw new Exception("A local workspace URL is required.");Application.Run(new Studio(uri,args[1],args.Length>2&&!string.IsNullOrWhiteSpace(args[2])?args[2]:null,"installed-evergreen")); }
  catch(Exception error){MessageBox.Show("Could not open KesslurClothTool. Install Microsoft Edge WebView2 Evergreen Runtime. Download: https://developer.microsoft.com/microsoft-edge/webview2/\n\n"+error.Message,"KesslurClothTool",MessageBoxButtons.OK,MessageBoxIcon.Error);Environment.ExitCode=1;}
 }
}
internal sealed class Studio:Form {
 string? lastExportPath;
 static string ArchiveText(ZipArchive archive,string name){var entry=archive.GetEntry(name)??archive.GetEntry("legacy/"+name);if(entry==null||entry.Length>1024*1024)return "";using var reader=new StreamReader(entry.Open());return reader.ReadToEnd();}
 readonly WebView2 web=new(){Dock=DockStyle.Fill};readonly Uri origin;readonly string profile;readonly string? report;readonly string runtimeFolder;bool closing=false;bool closeReady=false;bool exporting=false,savingProject=false,saveSucceeded=false;readonly HttpClient client=new(){Timeout=Timeout.InfiniteTimeSpan};readonly Stopwatch watch=Stopwatch.StartNew();
 public Studio(Uri origin,string profile,string? report,string runtimeFolder){this.origin=origin;this.profile=profile;this.report=report;this.runtimeFolder=runtimeFolder;Text="KesslurClothTool";if(Environment.ProcessPath is string executable)Icon=System.Drawing.Icon.ExtractAssociatedIcon(executable);Width=1600;Height=1000;MinimumSize=new Size(720,380);StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.None;BackColor=Color.FromArgb(19,31,49);Controls.Add(web);Load+=(_,_)=>MaximizeStudio();Resize+=(_,_)=>UpdateWindowChrome();if(report!=null){ShowInTaskbar=false;Opacity=0;}Shown+=async(_,_)=>{try{await Init();}catch(Exception ex){if(report!=null){File.WriteAllText(report,JsonSerializer.Serialize(new{error=ex.ToString()}));Close();}else{MessageBox.Show(ex is WebView2RuntimeNotFoundException?"Microsoft Edge WebView2 Evergreen Runtime is required. Install it, then reopen the app.\n\nDownload: https://developer.microsoft.com/microsoft-edge/webview2/\n\nSee PREREQUISITES.txt in the application folder.":ex.Message,"KesslurClothTool");Environment.ExitCode=1;Close();}}};FormClosing+=OnClosing;}
 async Task Init(){
  CoreWebView2Environment.GetAvailableBrowserVersionString();Directory.CreateDirectory(profile);var environment=await CoreWebView2Environment.CreateAsync(null,profile,new CoreWebView2EnvironmentOptions());await web.EnsureCoreWebView2Async(environment);
  web.CoreWebView2.Settings.AreDevToolsEnabled=report!=null;web.CoreWebView2.Settings.AreDefaultContextMenusEnabled=false;web.CoreWebView2.Settings.IsStatusBarEnabled=false;
  bool nativeCaptionDrag=false;
  try{
   web.CoreWebView2.Settings.IsNonClientRegionSupportEnabled=true;
   nativeCaptionDrag=true;
  }catch(NotImplementedException){}
  web.CoreWebView2.NavigationStarting+=(_,e)=>{if(Uri.TryCreate(e.Uri,UriKind.Absolute,out var target)&&target.Scheme!="blob"&&target.GetLeftPart(UriPartial.Authority)!=origin.GetLeftPart(UriPartial.Authority))e.Cancel=true;};
  web.CoreWebView2.WebMessageReceived+=async(_,e)=>{if(new Uri(e.Source).GetLeftPart(UriPartial.Authority)!=origin.GetLeftPart(UriPartial.Authority))return;try{var message=JsonDocument.Parse(e.WebMessageAsJson).RootElement;var type=message.GetProperty("type").GetString();if(type=="export")await Export(message);else if(type=="open-photo")await OpenPhoto(message);else if(type=="drag-texture")await DragTexture(message);else if(type=="read-dropped-texture")await ReadDroppedTexture(message,e);else if(type=="resolve-import-package-paths")ResolveImportPackagePaths(message,e);else if(type=="recover-winrar-drop")await RecoverWinRarDrop(message);else if(type=="window-control")ControlWindow(message.GetProperty("action").GetString());else if(type=="reveal-export"&&lastExportPath!=null&&File.Exists(lastExportPath)){Process.Start(new ProcessStartInfo("explorer.exe","/select,\""+lastExportPath+"\""){UseShellExecute=true});}else if(type=="choose-project-file"){using var picker=new OpenFileDialog{Title="Open clothing project",Filter="Clothing projects (*.clothroom)|*.clothroom"};Post(new{type="project-file-selected",path=picker.ShowDialog(this)==DialogResult.OK?picker.FileName:null});}else if(type=="choose-import-folders"){var picker=new Microsoft.Win32.OpenFolderDialog{Title="Select a clothing or installed game folder",Multiselect=true};var folders=picker.ShowDialog()==true?picker.FolderNames:Array.Empty<string>();Post(new{type="import-folders-selected",folders});}else if(type=="choose-game-folder"){using var folder=new FolderBrowserDialog{Description="Choose your GTA V Legacy installation folder",UseDescriptionForTitle=true};if(folder.ShowDialog(this)==DialogResult.OK)Post(new{type="game-folder-selected",path=folder.SelectedPath});}else if(type=="open-workspace"){using var session=JsonDocument.Parse(await client.GetStringAsync(new Uri(origin,"/api/session")));var folder=session.RootElement.GetProperty("storage").GetString();if(folder!=null&&Directory.Exists(folder))Process.Start(new ProcessStartInfo("explorer.exe","\""+folder+"\""){UseShellExecute=true});}}catch(Exception error){Debug.WriteLine(error.Message);}};
  web.CoreWebView2.NavigationCompleted+=(_,_)=>UpdateWindowChrome();
  web.CoreWebView2.NewWindowRequested+=(_,e)=>e.Handled=true;
  web.ZoomFactorChanged+=(_,_)=>NotifyZoom();
  web.CoreWebView2.DownloadStarting+=(_,e)=>{
   var name=Path.GetFileName(e.ResultFilePath);
   using var save=new SaveFileDialog{FileName=name,OverwritePrompt=true,Filter="All files (*.*)|*.*"};
   if(Path.GetExtension(name).Equals(".glb",StringComparison.OrdinalIgnoreCase)){
    save.Filter="glTF binary model (*.glb)|*.glb";
    save.DefaultExt="glb";
   }
   else if(Path.GetExtension(name).Equals(".zip",StringComparison.OrdinalIgnoreCase)){
    save.Filter="ZIP archives (*.zip)|*.zip";
    save.DefaultExt="zip";
   }
   if(save.ShowDialog(this)!=DialogResult.OK)e.Cancel=true;
   else e.ResultFilePath=save.FileName;
  };
  await web.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync("window.kesslurDesktop=true;window.kesslurNativeCaptionDrag="+JsonSerializer.Serialize(nativeCaptionDrag)+";");web.CoreWebView2.Navigate(origin.ToString());
  if(report!=null){var timer=new System.Windows.Forms.Timer{Interval=250};timer.Tick+=async(_,_)=>{timer.Stop();try{var ready=await web.CoreWebView2.ExecuteScriptAsync("!!window.clothroom");if(ready=="true"){
   var openedMaximized=WindowState==FormWindowState.Maximized;
   var borderless=FormBorderStyle==FormBorderStyle.None;
   var workArea=Screen.FromHandle(Handle).WorkingArea;
   var startupBounds=Bounds;
   var startupContent=RectangleToScreen(web.Bounds);
   var fitsWorkArea=startupContent==workArea;
   var windowControls=await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('.window-controls button').length");
   await web.CoreWebView2.ExecuteScriptAsync("document.querySelector('[data-window-action=maximize]').click();");
   await Task.Delay(250);
   var restored=WindowState==FormWindowState.Normal;
   var roundedRestored=Region is { } shape&&!shape.IsVisible(0,0)&&!shape.IsVisible(Width-1,Height-1)&&shape.IsVisible(Width/2,Height/2);
   await web.CoreWebView2.ExecuteScriptAsync("document.querySelector('[data-window-action=maximize]').click();");
   await Task.Delay(250);
   var maximizedAgain=WindowState==FormWindowState.Maximized;
   var squareMaximized=Region==null;
   // Programmatic setters do not raise WebView2 user-zoom events; exercise the same notification explicitly.
   web.ZoomFactor=1.25;NotifyZoom();await Task.Delay(120);var zoomIn=await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('interface-zoom')?.textContent");
   web.ZoomFactor=.9;NotifyZoom();await Task.Delay(120);var zoomOut=await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('interface-zoom')?.textContent");
   web.ZoomFactor=1;NotifyZoom();await Task.Delay(120);var zoomReset=await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('interface-zoom')?.textContent");
   await Task.Delay(1500);var zoomHidden=await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('interface-zoom')?.hidden===true");
   using(var session=JsonDocument.Parse(await client.GetStringAsync(new Uri(origin,"/api/session")))){var token=session.RootElement.GetProperty("token").GetString();await web.CoreWebView2.ExecuteScriptAsync("(async()=>{try{const {nativeExport}=await import('/app/desktop_bridge.js');window.desktopBridgeTest=await nativeExport(clothroom.project,false,"+JsonSerializer.Serialize(token)+");}catch(e){window.desktopBridgeError=e.message;}})();");for(int i=0;i<600;i++){if(await web.CoreWebView2.ExecuteScriptAsync("window.desktopBridgeTest===true||!!window.desktopBridgeError")=="true")break;await Task.Delay(100);}}
   var result=await web.CoreWebView2.ExecuteScriptAsync("JSON.stringify((()=>{const r=clothroom.room,g=r.renderer.getContext(),d=g.getExtension('WEBGL_debug_renderer_info');return {standalone:window.kesslurDesktop===true,items:clothroom.project.items.length,gpu:d?g.getParameter(d.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER),cpuThreads:navigator.hardwareConcurrency,version:document.querySelector('.brand-icon').title,ready:true,nativeExport:window.desktopBridgeTest===true,nativeExportError:window.desktopBridgeError||null,exportFinished:!!document.getElementById('export-finished')?.open,exportInstructions:document.getElementById('finished-instructions')?.textContent,exportFolderAction:!document.getElementById('finished-open')?.hidden};})())");
   var details=JsonSerializer.Deserialize<Dictionary<string,JsonElement>>(JsonSerializer.Deserialize<string>(result)!)!;
   details["windowChrome"]=JsonSerializer.SerializeToElement(new{openedMaximized,borderless,fitsWorkArea,buttons=int.Parse(windowControls),restored,maximizedAgain,roundedRestored,squareMaximized});
   details["windowGeometry"]=JsonSerializer.SerializeToElement(new{bounds=startupBounds,content=startupContent,workArea,dpi=DeviceDpi});
   details["zoomIndicator"]=JsonSerializer.SerializeToElement(new{zoomIn=JsonSerializer.Deserialize<string>(zoomIn),zoomOut=JsonSerializer.Deserialize<string>(zoomOut),zoomReset=JsonSerializer.Deserialize<string>(zoomReset),hidden=zoomHidden=="true"});
   details["runtimeMode"]=JsonSerializer.SerializeToElement(runtimeFolder);details["runtimeVersion"]=JsonSerializer.SerializeToElement(environment.BrowserVersionString);details["browserProcessPath"]=JsonSerializer.SerializeToElement(Process.GetProcessById((int)web.CoreWebView2.BrowserProcessId).MainModule!.FileName);
   Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(report))!);File.WriteAllText(report,JsonSerializer.Serialize(details));using var image=File.Create(report+".png");await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,image);Close();return;
  }if(watch.Elapsed.TotalSeconds>180){File.WriteAllText(report,JsonSerializer.Serialize(new{error="Desktop startup timed out"}));Close();return;}}
  catch(Exception error){File.WriteAllText(report,JsonSerializer.Serialize(new{error=error.ToString()}));Close();return;}
  timer.Start();};timer.Start();}
 }
 protected override CreateParams CreateParams {
  get {
   const int caption=0x00C00000, sizingFrame=0x00040000, systemMenu=0x00080000;
   const int minimizeBox=0x00020000, maximizeBox=0x00010000;
   var parameters=base.CreateParams;
   parameters.Style|=caption|sizingFrame|systemMenu|minimizeBox|maximizeBox;
   return parameters;
  }
 }
 [DllImport("user32.dll")]
 static extern bool ReleaseCapture();
 [DllImport("user32.dll")]
 static extern IntPtr SendMessage(IntPtr window,int message,IntPtr wParam,IntPtr lParam);
 int ResizeEdge=>WindowState==FormWindowState.Normal?Math.Max(4,DeviceDpi*6/96):0;
 Size roundedSize;
 int roundedDpi;
 protected override void OnDpiChanged(DpiChangedEventArgs e){
  base.OnDpiChanged(e);
  UpdateWindowChrome();
 }
 void UpdateWindowRegion(){
  if(WindowState!=FormWindowState.Normal){
   if(Region!=null)Region=null;
   return;
  }
  if(Region!=null&&roundedSize==Size&&roundedDpi==DeviceDpi)return;
  var diameter=Math.Min(32f*DeviceDpi/96,Math.Min(Width,Height));
  if(diameter<=0)return;
  using var outline=new System.Drawing.Drawing2D.GraphicsPath();
  outline.AddArc(0,0,diameter,diameter,180,90);
  outline.AddArc(Width-diameter,0,diameter,diameter,270,90);
  outline.AddArc(Width-diameter,Height-diameter,diameter,diameter,0,90);
  outline.AddArc(0,Height-diameter,diameter,diameter,90,90);
  outline.CloseFigure();
  Region=new Region(outline);
  roundedSize=Size;
  roundedDpi=DeviceDpi;
 }
 void UpdateWindowChrome(){
  var padding=new Padding(ResizeEdge);
  if(WindowState==FormWindowState.Maximized){
   // Windows can extend the native resize frame outside the working area.
   // Keep the WebView aligned with the working area at the current DPI.
   var work=Screen.FromHandle(Handle).WorkingArea;
   var client=RectangleToScreen(ClientRectangle);
   padding=new Padding(Math.Max(0,work.Left-client.Left),Math.Max(0,work.Top-client.Top),
    Math.Max(0,client.Right-work.Right),Math.Max(0,client.Bottom-work.Bottom));
  }
  Padding=padding;
  UpdateWindowRegion();
  Post(new{type="window-state",maximized=WindowState==FormWindowState.Maximized});
 }
 void MaximizeStudio(){
  MaximizedBounds=Screen.FromHandle(Handle).WorkingArea;
  WindowState=FormWindowState.Maximized;
 }
 void ControlWindow(string? action){
  switch(action){
   case "state":UpdateWindowChrome();break;
   case "minimize":WindowState=FormWindowState.Minimized;break;
   case "maximize":
    if(WindowState==FormWindowState.Maximized)WindowState=FormWindowState.Normal;
    else MaximizeStudio();
    break;
   case "close":Close();break;
   case "drag":
    var cursor=Cursor.Position;
    var screenPoint=unchecked((int)(((uint)cursor.Y&0xffff)<<16|((uint)cursor.X&0xffff)));
    ReleaseCapture();
    SendMessage(Handle,0x00A1,(IntPtr)2,(IntPtr)screenPoint);
    break;
  }
 }
 protected override void WndProc(ref Message message){
  // The form paints its own frame. Suppress the system resize frame on repaint and activation.
  if(message.Msg==0x0085){
   message.Result=IntPtr.Zero;
   return;
  }
  if(message.Msg==0x0086)message.LParam=new IntPtr(-1);
  if(message.Msg==0x0083&&message.WParam!=IntPtr.Zero){
   message.Result=IntPtr.Zero;
   return;
  }
  base.WndProc(ref message);
  if(message.Msg!=0x0084||ResizeEdge==0||message.Result!=(IntPtr)1)return;
  var coordinates=message.LParam.ToInt64();
  var point=PointToClient(new Point(unchecked((short)coordinates),unchecked((short)(coordinates>>16))));
  int edge=ResizeEdge;
  bool left=point.X<edge,right=point.X>=ClientSize.Width-edge,top=point.Y<edge,bottom=point.Y>=ClientSize.Height-edge;
  int hit=top?(left?13:right?14:12):bottom?(left?16:right?17:15):left?10:right?11:1;
  message.Result=(IntPtr)hit;
 }
 async Task RecoverWinRarDrop(JsonElement message){
  var request=message.GetProperty("request").GetGuid();
  try{
   var files=message.GetProperty("files").EnumerateArray().Select(file=>(
    Name:file.GetProperty("name").GetString()??"", Size:file.GetProperty("size").GetInt64()
   )).ToArray();
   var folders=message.TryGetProperty("folders",out var list)?list.EnumerateArray().Select(folder=>folder.GetString()??"").ToArray():Array.Empty<string>();
   var data=await WinRarDrop.Read(files,folders);
   if(data!=null)for(int index=0;index<data.Length;index++)
    Post(new{type="winrar-drop-file",request,index,name=data[index].Name,data=Convert.ToBase64String(data[index].Bytes)});
   Post(new{type="winrar-drop-finished",request,ok=data!=null});
  }catch(Exception error)when(error is IOException or InvalidDataException or UnauthorizedAccessException or InvalidOperationException or ArgumentException){
   Debug.WriteLine(error.Message);
   Post(new{type="winrar-drop-finished",request,ok=false,error=error is InvalidDataException?error.Message:null});
  }
 }
 async Task ReadDroppedTexture(JsonElement message,CoreWebView2WebMessageReceivedEventArgs args){
  var request=message.GetProperty("request").GetGuid();
  string? data=null;
  try{
   // Accept only the file handle attached by WebView2 to this drop message.
   var path=args.AdditionalObjects.SingleOrDefault() switch{
    System.IO.FileInfo file=>file.FullName,
    CoreWebView2File file=>file.Path,
    _=>null
   };
   if(path!=null&&new[]{".png",".jpg",".jpeg",".webp",".dds"}.Contains(Path.GetExtension(path),StringComparer.OrdinalIgnoreCase)){
    using var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete,65536,true);
    // Keep large images on the regular streamed upload path.
    if(stream.Length is >0 and <=16*1024*1024){
     var bytes=new byte[(int)stream.Length];
     await stream.ReadExactlyAsync(bytes);
     data=Convert.ToBase64String(bytes);
    }
   }
  }catch(Exception error)when(error is IOException or UnauthorizedAccessException or ArgumentException or InvalidOperationException){
   Debug.WriteLine(error.Message);
  }
  Post(new{type="dropped-texture-bytes",request,data});
 }
 void ResolveImportPackagePaths(JsonElement message,CoreWebView2WebMessageReceivedEventArgs args){
  var request=message.GetProperty("request").GetGuid();
  var paths=args.AdditionalObjects.Take(4).Select(file=>file switch{
   FileInfo info=>info.FullName,
   CoreWebView2File webFile=>webFile.Path,
   _=>null
  }).Where(path=>!string.IsNullOrEmpty(path)&&new[]{".pak",".utoc",".ucas"}.Contains(Path.GetExtension(path),StringComparer.OrdinalIgnoreCase)).ToArray();
  Post(new{type="import-package-paths",request,paths});
 }
 async Task DragTexture(JsonElement message){
  var path=message.GetProperty("path").GetString()??"";
  if(!System.Text.RegularExpressions.Regex.IsMatch(path,@"^/assets/[a-f0-9]{64}/[^/?#]+$"))return;
  var name=Path.GetFileName(message.GetProperty("name").GetString()??"Texture.png");
  if(string.IsNullOrWhiteSpace(name)||name.IndexOfAny(Path.GetInvalidFileNameChars())>=0)return;
  var root=Path.Combine(Path.GetTempPath(),"KesslurClothTool-textures");
  Directory.CreateDirectory(root);
  foreach(var old in Directory.EnumerateDirectories(root)){
   if(Directory.GetLastWriteTimeUtc(old)<DateTime.UtcNow.AddDays(-1)){
    foreach(var file in Directory.EnumerateFiles(old))try{File.Delete(file);}catch(IOException){}
    try{Directory.Delete(old);}catch(IOException){}
   }
  }
  var folder=Directory.CreateDirectory(Path.Combine(root,Guid.NewGuid().ToString("N"))).FullName;
  var filePath=Path.Combine(folder,name);
  using(var response=await client.GetAsync(new Uri(origin,path),HttpCompletionOption.ResponseHeadersRead)){
   response.EnsureSuccessStatusCode();
   if(response.Content.Headers.ContentLength is not long length||length>64*1024*1024)return;
   using var output=File.Create(filePath);
   await response.Content.CopyToAsync(output);
  }
  var data=new DataObject();
  data.SetData(DataFormats.FileDrop,new[]{filePath});
  DoDragDrop(data,DragDropEffects.Copy);
 }
 void NotifyZoom()=>Post(new{type="interface-zoom",percent=Math.Round(web.ZoomFactor*100)});
 void Post(object value){if(!web.IsDisposed&&web.CoreWebView2!=null)web.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(value));}
 async Task Poll(string id,CancellationToken token){try{while(!token.IsCancellationRequested){using var response=await client.GetAsync(new Uri(origin,"/api/work-progress/"+id),token);using var state=JsonDocument.Parse(await response.Content.ReadAsStringAsync(token));var row=state.RootElement;Post(new{type="export-progress",id,label=row.GetProperty("label").GetString(),done=row.GetProperty("done").GetInt64(),total=row.GetProperty("total").GetInt64()});await Task.Delay(250,token);}}catch(OperationCanceledException){}catch(HttpRequestException){}catch(JsonException){}}
 delegate bool WindowEnumerator(IntPtr window,IntPtr state);
 [DllImport("user32.dll")] static extern bool EnumWindows(WindowEnumerator callback,IntPtr state);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr window,StringBuilder text,int maxCount);
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);

 async Task OpenPhoto(JsonElement message){
  var id=message.GetProperty("id").GetString();
  var opened=false;
  try{
   var path=message.GetProperty("path").GetString();
   var pictures=Environment.GetFolderPath(Environment.SpecialFolder.MyPictures);
   if(string.IsNullOrEmpty(path)||string.IsNullOrEmpty(pictures)||!Path.IsPathFullyQualified(path))return;
   var full=Path.GetFullPath(path);
   var name=Path.GetFileName(full);
   if(!string.Equals(Path.GetDirectoryName(full),pictures.TrimEnd(Path.DirectorySeparatorChar),StringComparison.OrdinalIgnoreCase)
    ||!System.Text.RegularExpressions.Regex.IsMatch(name,@"^Outfit-\d{4}-\d{2}-\d{2}-\d{6}-[0-9a-f]{6}\.png$")||!File.Exists(full))return;
   using var viewer=Process.Start(new ProcessStartInfo(full){UseShellExecute=true});
   opened=true;
   var stem=Path.GetFileNameWithoutExtension(name);
   for(var attempt=0;attempt<20&&GetForegroundWindow()==Handle;attempt++){
    IntPtr match=IntPtr.Zero;
    var caption=new StringBuilder(512);
    EnumWindows((window,_)=>{
     if(!IsWindowVisible(window)||GetWindowText(window,caption,caption.Capacity)==0||
      !caption.ToString().Contains(stem,StringComparison.OrdinalIgnoreCase))return true;
     match=window;
     return false;
    },IntPtr.Zero);
    if(match!=IntPtr.Zero&&SetForegroundWindow(match))break;
    await Task.Delay(100);
   }
  }catch(System.ComponentModel.Win32Exception error){Debug.WriteLine(error.Message);}
  finally{Post(new{type="photo-opened",id,opened});}
 }

 async Task<bool> MatchesSavedProject(string? path,string? id){
  if(string.IsNullOrWhiteSpace(path)||string.IsNullOrWhiteSpace(id)||!Path.IsPathFullyQualified(path)||!Path.GetExtension(path).Equals(".clothroom",StringComparison.OrdinalIgnoreCase)||!File.Exists(path))return false;
  try{
   using var project=JsonDocument.Parse(await File.ReadAllTextAsync(path));
   return project.RootElement.TryGetProperty("id",out var savedId)&&savedId.GetString()==id;
  }catch(JsonException){return false;}catch(InvalidOperationException){return false;}
 }
 async Task Export(JsonElement message){
  var id=message.GetProperty("id").GetString()!;if(!Guid.TryParse(id,out _))return;if(exporting){Post(new{type="export-complete",id,error="An export is already running."});return;}exporting=true;savingProject=message.TryGetProperty("saveOnly",out var saveOnly)&&saveOnly.GetBoolean();saveSucceeded=false;string? temporary=null;
  try{
   bool game=message.GetProperty("game").GetBoolean();var project=message.GetProperty("project");string title=project.GetProperty("name").GetString()??"clothing";foreach(var ch in Path.GetInvalidFileNameChars())title=title.Replace(ch,'_');string destination;
   if(report!=null)destination=report+(savingProject?".clothroom":".export.zip");
   else if(savingProject&&message.TryGetProperty("destination",out var location)&&location.ValueKind==JsonValueKind.String&&await MatchesSavedProject(location.GetString(),project.GetProperty("id").GetString()))destination=location.GetString()!;
   else{using var save=new SaveFileDialog{Title=savingProject?"Save clothing project":"Export clothing pack",FileName=title+(savingProject?".clothroom":game?".fivem.zip":".clothroom.zip"),Filter=savingProject?"Clothing projects (*.clothroom)|*.clothroom":"ZIP archives (*.zip)|*.zip",OverwritePrompt=true};if(save.ShowDialog(this)!=DialogResult.OK){Post(new{type="export-complete",id,cancelled=true});return;}destination=save.FileName;}
   if(savingProject){
    Post(new{type="export-progress",id,label="Writing project file",done=0,total=1});
    temporary=destination+"."+Guid.NewGuid().ToString("N")+".partial";
    await File.WriteAllTextAsync(temporary,project.GetRawText(),Encoding.UTF8);
    File.Move(temporary,destination,true);temporary=null;saveSucceeded=true;
    Post(new{type="export-complete",id,cancelled=false,path=destination});
    return;
   }
   Post(new{type="export-progress",id,label="Preparing archive",done=0,total=1});
   using var request=new HttpRequestMessage(HttpMethod.Post,new Uri(origin,game?"/api/build":"/api/export"));request.Headers.Add("X-Clothroom-Token",message.GetProperty("token").GetString());request.Headers.Add("X-Work-Id",id);request.Content=new StringContent(project.GetRawText(),Encoding.UTF8,"application/json");
   using var cancel=new CancellationTokenSource();var poll=Poll(id,cancel.Token);HttpResponseMessage response;try{response=await client.SendAsync(request,HttpCompletionOption.ResponseHeadersRead);}finally{cancel.Cancel();await poll;}
   using(response){if(!response.IsSuccessStatusCode){using var error=JsonDocument.Parse(await response.Content.ReadAsStringAsync());throw new Exception(error.RootElement.GetProperty("error").GetString());}
    var total=response.Content.Headers.ContentLength??0;long done=0;Post(new{type="export-progress",id,label="Saving archive bytes",done,total});temporary=destination+"."+Guid.NewGuid().ToString("N")+".partial";await using(var source=await response.Content.ReadAsStreamAsync())await using(var file=new FileStream(temporary,FileMode.CreateNew,FileAccess.Write,FileShare.None,1024*1024,true)){byte[] buffer=new byte[1024*1024];int count;var update=Stopwatch.StartNew();while((count=await source.ReadAsync(buffer))>0){await file.WriteAsync(buffer.AsMemory(0,count));done+=count;if(update.ElapsedMilliseconds>100){Post(new{type="export-progress",id,label="Saving archive bytes",done,total});update.Restart();}}await file.FlushAsync();}
    File.Move(temporary,destination,true);temporary=null;saveSucceeded=true;Post(new{type="export-progress",id,label="Archive saved",done,total});lastExportPath=destination;string instructions="",dependencies="",targetBuild="";try{using var archive=ZipFile.OpenRead(destination);instructions=ArchiveText(archive,game?"INSTALL.txt":"README.txt");dependencies=ArchiveText(archive,"external-dependencies.txt");targetBuild=ArchiveText(archive,"target-game-build.txt").Split('\n')[0].Replace("Selected target: ","").Trim();}catch(InvalidDataException){}Post(new{type="export-complete",id,cancelled=false,path=destination,instructions,dependencies,targetBuild});
   }
  }catch(Exception error){Post(new{type="export-complete",id,error=error.Message});}finally{if(temporary!=null)try{File.Delete(temporary);}catch{}exporting=false;}
 }
 async void OnClosing(object? sender,FormClosingEventArgs e){
  if(closeReady)return;e.Cancel=true;if(closing)return;
  if(exporting&&!savingProject){MessageBox.Show("Please wait for the export to finish.","KesslurClothTool");return;}
  closing=true;
  try{
   if(web.CoreWebView2!=null){
    if(exporting){
     while(exporting)await Task.Delay(100);
     if(!saveSucceeded){closing=false;return;}
     while(await web.CoreWebView2.ExecuteScriptAsync("!!window.clothroom?.isSaving?.()")=="true")await Task.Delay(100);
    }
    bool explicitSave=false;
    var dirty=await web.CoreWebView2.ExecuteScriptAsync("!!window.clothroom?.hasUnsavedChanges?.()");
    if(report==null&&dirty=="true"){
     var choice=MessageBox.Show("Save your changes before closing?\n\nYes saves this pack. No closes without saving the latest changes.","KesslurClothTool",MessageBoxButtons.YesNoCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button1);
     if(choice==DialogResult.Cancel){closing=false;return;}
     explicitSave=choice==DialogResult.Yes;
    }
    if(explicitSave){
     await web.CoreWebView2.ExecuteScriptAsync("window.desktopSaveDone=false;window.desktopSaveCancelled=false;window.desktopSaveError=null;(async()=>{try{if(window.clothroom)window.desktopSaveCancelled=(await clothroom.save(true))===false;}catch(e){window.desktopSaveError=e.message;}finally{window.desktopSaveDone=true;}})();");
     while(await web.CoreWebView2.ExecuteScriptAsync("window.desktopSaveDone===true")!="true")await Task.Delay(100);
     if(await web.CoreWebView2.ExecuteScriptAsync("window.desktopSaveCancelled===true")=="true"){closing=false;return;}
     var error=await web.CoreWebView2.ExecuteScriptAsync("window.desktopSaveError||(!window.desktopSaveDone?\"Save timed out\":null)");
     if(error!="null"&&report==null&&MessageBox.Show("Could not save your latest changes. Close anyway?\n\n"+JsonSerializer.Deserialize<string>(error),"KesslurClothTool",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes){closing=false;return;}
    }
   }
  }catch(Exception error){if(report==null){MessageBox.Show("Could not check your unsaved changes. Please try closing again.\n\n"+error.Message,"KesslurClothTool");closing=false;return;}}
  closeReady=true;
  // Keep the custom frame visible through confirmation, then hide it before tearing down WebView2.
  Opacity=0;
  Hide();
  BeginInvoke(new Action(()=>{
   web.Dispose();
   Close();
  }));
 }

}
