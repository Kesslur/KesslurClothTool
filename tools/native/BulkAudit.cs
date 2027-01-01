using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Collections;
using System.Reflection;
using System.Security.Cryptography;
using System.Text.Json;
using System.Diagnostics;
public static class BulkAudit {
 static object Read(object value,string name)=>value?.GetType().GetProperty(name)?.GetValue(value)??value?.GetType().GetField(name)?.GetValue(value);
 static int Number(object value)=>value==null?0:Convert.ToInt32(value);
 static object TextureInfo(Texture texture){
  var dds=SafeTextureXml.Dds(texture);if(dds==null||dds.Length<128)throw new Exception("Texture has no valid DDS data: "+texture.Name);
  var width=BitConverter.ToInt32(dds,16);var height=BitConverter.ToInt32(dds,12);var mips=Math.Max(1,BitConverter.ToInt32(dds,28));if(width<1||height<1||mips>32)throw new Exception("Invalid texture dimensions/mips: "+texture.Name);
  var fourcc=System.Text.Encoding.ASCII.GetString(dds,84,4);var block=fourcc=="DXT1"||fourcc=="ATI1"||fourcc=="BC4U"?8:new[]{"DXT3","DXT5","ATI2","BC5U"}.Contains(fourcc)?16:0;long expected=0;
  if(block>0){int w=width,h=height;for(int i=0;i<mips;i++){expected+=(long)Math.Max(1,(w+3)/4)*Math.Max(1,(h+3)/4)*block;w=Math.Max(1,w/2);h=Math.Max(1,h/2);}if(dds.Length-128<expected)throw new Exception("Truncated texture mip data: "+texture.Name);}
  return new {name=texture.Name,width,height,mips,format=texture.Format.ToString(),ddsBytes=dds.Length};
 }
 static object ModelInfo(YddFile file){
  var output=new List<object>();var embedded=new List<object>();int drawableCount=0;
  foreach(var drawable in file.Drawables??Array.Empty<Drawable>()){
   drawableCount++;foreach(var texture in drawable.ShaderGroup?.TextureDictionary?.Textures?.data_items??Array.Empty<Texture>())embedded.Add(TextureInfo(texture));
   var levels=new[]{("High",drawable.DrawableModels?.High??drawable.AllModels),("Medium",drawable.DrawableModels?.Med),("Low",drawable.DrawableModels?.Low),("VeryLow",drawable.DrawableModels?.VLow)};
   foreach(var (lod,models)in levels){if(models==null)continue;foreach(var model in models)foreach(var geo in model.Geometries??Array.Empty<DrawableGeometry>()){
    var count=geo.VerticesCount;var indices=geo.IndexBuffer?.Indices??Array.Empty<ushort>();var vertex=geo.VertexData?.VertexBytes;var stride=geo.VertexStride;
    if(indices.Length==0&&count==0)continue;
    if(count<1||stride<12||vertex==null||vertex.Length<(long)count*stride)throw new Exception("Invalid vertex buffer at "+lod);
    if(indices.Length%3!=0||indices.Any(i=>i>=count))throw new Exception("Invalid triangle indices at "+lod);
    for(int i=0;i<count;i++)for(int axis=0;axis<3;axis++){var value=BitConverter.ToSingle(vertex,i*stride+axis*4);if(!float.IsFinite(value))throw new Exception("Non-finite vertex position at "+lod);}
    output.Add(new{lod,vertices=(int)count,triangles=indices.Length/3,stride=(int)stride,data2=Read(geo.VertexBuffer,"Data2")!=null});
   }}
  }
  if(drawableCount==0||output.Count==0)throw new Exception("Model contains no drawable geometry");
  return new{drawables=drawableCount,geometries=output,embeddedTextures=embedded};
 }
 static void Atomic(string path,object value){var temp=path+".tmp";File.WriteAllText(temp,JsonSerializer.Serialize(value));File.Move(temp,path,true);}
 public static void Probe(string input,string output){IEnumerable<Texture> textures;if(Path.GetExtension(input).Equals(".ytd",StringComparison.OrdinalIgnoreCase)){var file=new YtdFile();file.Load(File.ReadAllBytes(input));textures=file.TextureDict.Textures.data_items;}else{var file=new YddFile();file.Load(File.ReadAllBytes(input));textures=file.Drawables.SelectMany(d=>d.ShaderGroup?.TextureDictionary?.Textures?.data_items??Array.Empty<Texture>());}var values=new List<object>();foreach(var t in textures){var data=Read(t,"Data");string failure=null,singleMipFailure=null;try{DDSIO.GetDDSFile(t);}catch(Exception e){failure=e.Message;}var prop=t.GetType().GetProperty("Levels");var saved=prop.GetValue(t);try{prop.SetValue(t,Convert.ChangeType(1,prop.PropertyType));DDSIO.GetDDSFile(t);}catch(Exception e){singleMipFailure=e.GetBaseException().Message;}finally{prop.SetValue(t,saved);}var raw=Read(data,"FullData")as byte[];values.Add(new{name=t.Name,width=t.Width,height=t.Height,format=t.Format.ToString(),levels=Number(Read(t,"Levels")),stride=Number(Read(t,"Stride")),rawBytes=raw?.Length,rawHash=raw==null?null:Convert.ToHexString(SHA256.HashData(raw)),failure,singleMipFailure});}File.WriteAllText(Path.Combine(output,"probe.json"),JsonSerializer.Serialize(values));}
 public static void Run(string input,string output){
  using var document=JsonDocument.Parse(File.ReadAllText(input));var files=document.RootElement.GetProperty("files").EnumerateArray().ToArray();var log=Path.Combine(output,"audit.jsonl");var completed=new Dictionary<string,JsonElement>(StringComparer.OrdinalIgnoreCase);
  if(File.Exists(log))foreach(var line in File.ReadLines(log)){try{var row=JsonDocument.Parse(line).RootElement.Clone();completed[row.GetProperty("relative").GetString()]=row;}catch{}}
  int done=0,errors=0;long totalBytes=0;var watch=Stopwatch.StartNew();using var writer=new StreamWriter(log,true){AutoFlush=true};
  foreach(var record in files){var path=Path.GetFullPath(record.GetProperty("path").GetString());var relative=record.GetProperty("relative").GetString();var info=new FileInfo(path);done++;totalBytes+=info.Length;
   if(completed.TryGetValue(relative,out var old)&&old.GetProperty("size").GetInt64()==info.Length&&old.GetProperty("mtime").GetInt64()==info.LastWriteTimeUtc.Ticks){if(old.GetProperty("ok").GetBoolean())continue;}
   string hash=null;object details=null;string error=null;var ext=info.Extension.ToLowerInvariant();uint version=0;
   try{var bytes=File.ReadAllBytes(path);hash=Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();if(bytes.Length>=8)version=BitConverter.ToUInt32(bytes,4);RpfManager.IsGen9=ext==".ydd"&&version==159||ext==".ytd"&&version==5;
    if(ext==".ydd"){var file=new YddFile();file.Load(bytes);details=ModelInfo(file);}
    else if(ext==".ytd"){var file=new YtdFile();file.Load(bytes);var textures=file.TextureDict?.Textures?.data_items??Array.Empty<Texture>();if(textures.Length==0)throw new Exception("Empty texture dictionary");details=new{textures=textures.Select(TextureInfo).ToArray()};}
    else if(ext==".ymt"){var file=new YmtFile();if(bytes.Length>=4&&System.Text.Encoding.ASCII.GetString(bytes,0,4)=="RSC7")file.Load(bytes);else file.Load(bytes,new RpfBinaryFileEntry{Name=info.Name});var xml=MetaXml.GetXml(file,out var name);if(string.IsNullOrWhiteSpace(xml))throw new Exception("Empty metadata");var folder=Path.Combine(output,"metadata");Directory.CreateDirectory(folder);File.WriteAllText(Path.Combine(folder,info.Name+".xml"),xml);details=new{xml=true};}
    else if(ext==".yld"){var file=new YldFile();RpfFile.LoadResourceFile(file,bytes,8);var xml=YldXml.GetXml(file,output);var folder=Path.Combine(output,"cloth");Directory.CreateDirectory(folder);File.WriteAllText(Path.Combine(folder,info.Name+".xml"),xml);details=new{xml=true};}
   }catch(Exception failure){error=failure.GetBaseException().Message;errors++;}
   writer.WriteLine(JsonSerializer.Serialize(new{relative,size=info.Length,mtime=info.LastWriteTimeUtc.Ticks,sha256=hash,version,ok=error==null,error,details}));
   if(done%50==0||done==files.Length){Atomic(Path.Combine(output,"progress.json"),new{done,total=files.Length,errors,bytes=totalBytes,elapsedSeconds=watch.Elapsed.TotalSeconds,current=relative});Console.WriteLine(done+"/"+files.Length+" files; errors="+errors);}
  }
  Atomic(Path.Combine(output,"progress.json"),new{done,total=files.Length,errors,bytes=totalBytes,elapsedSeconds=watch.Elapsed.TotalSeconds,current="Complete"});
  Atomic(Path.Combine(output,"summary.json"),new{done,total=files.Length,errors,bytes=totalBytes,elapsedSeconds=watch.Elapsed.TotalSeconds});Environment.ExitCode=errors>0?2:0;
 }
}
