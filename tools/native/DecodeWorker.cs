using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Text.Json;
public static class DecodeWorker {
 static void Safe(IEnumerable<Texture> textures){foreach(var texture in textures??Array.Empty<Texture>()){var name=texture.Name;if(string.IsNullOrEmpty(name)||name is "."or".."||name.Length>180||name.IndexOfAny(Path.GetInvalidFileNameChars())>=0)throw new Exception("Unsafe embedded texture name");}}
 public static byte[] EncodeTextureDictionary(string xml,string folder){
  var dictionary=XmlYtd.GetYtd(xml,folder);
  var bytes=dictionary.Save();
  var check=new YtdFile();
  check.Load(bytes);
  if(check.TextureDict==null)throw new InvalidDataException("YTD validation failed");
  return bytes;
 }
 public static byte[] EncodeDrawableDictionary(string xml,string folder,string originalModel=null){
  var drawable=originalModel==null?XmlYdd.GetYdd(xml,folder):RepairTexturePreservation.Encode(xml,folder,originalModel);
  var bytes=drawable.Save();
  var check=new YddFile();
  check.Load(bytes);
  if(check.Drawables==null||check.Drawables.Length==0)throw new InvalidDataException("YDD validation failed");
  return bytes;
 }
 public static void TextureInfo(string input,string output){
 using var request=JsonDocument.Parse(File.ReadAllText(input));var report=new List<object>();
 foreach(var record in request.RootElement.GetProperty("files").EnumerateArray()){
  var bytes=File.ReadAllBytes(record.GetProperty("path").GetString());
  RpfManager.IsGen9=bytes.Length>=8&&BitConverter.ToUInt32(bytes,4)==5;
  var file=new YtdFile();file.Load(bytes);var textures=file.TextureDict?.Textures?.data_items??[];
  var values=SafeTextureXml.WithSafeNames(textures,[],()=>textures.Select(t=>new {name=t.Name,width=t.Width,height=t.Height,mips=Convert.ToInt32(t.GetType().GetProperty("Levels")?.GetValue(t)??t.GetType().GetField("Levels")?.GetValue(t)??0)}).ToArray());
  report.Add(new {id=record.GetProperty("id").GetString(),textures=values});
 }
 File.WriteAllText(Path.Combine(output,"texture-info.json"),JsonSerializer.Serialize(report));
 }
 static object TextureSwatch(string path,string preferred){
  var bytes=File.ReadAllBytes(path);
  RpfManager.IsGen9=bytes.Length>=8&&BitConverter.ToUInt32(bytes,4)==5;
  var file=new YtdFile();file.Load(bytes);
  var textures=file.TextureDict?.Textures?.data_items??[];
  var atlases=textures.Where(t=>System.Text.RegularExpressions.Regex.IsMatch(t.Name??"",@"^cr_atlas_[a-z0-9]{1,12}_diff$",System.Text.RegularExpressions.RegexOptions.IgnoreCase)).Take(2).ToArray();
  var texture=atlases.Length==1?atlases[0]:textures.FirstOrDefault(t=>string.Equals(t.Name,preferred,StringComparison.OrdinalIgnoreCase));
  if(texture==null&&textures.Length==1)texture=textures[0];
  if(texture==null||System.Text.RegularExpressions.Regex.IsMatch(texture.Name??"",@"(?:^|[^a-z0-9])(normal|normals|normalmap|nrm|bump|bumpmap|spec|specular|roughness|gloss|glossiness|metallic|metalness|heightmap|occlusion|ao|orm|rma)(?:$|[^a-z0-9])",System.Text.RegularExpressions.RegexOptions.IgnoreCase))return null;
  var dds=SafeTextureXml.Dds(texture);
  int width=texture.Width,height=texture.Height;
  if(dds.Length>=128){
   var fourcc=System.Text.Encoding.ASCII.GetString(dds,84,4);
   int block=fourcc switch{"DXT1" or "ATI1" or "BC4U"=>8,"DXT2" or "DXT3" or "DXT4" or "DXT5" or "ATI2" or "BC5U"=>16,_=>0};
   bool raw=fourcc=="\0\0\0\0"&&(BitConverter.ToUInt32(dds,80)&64)!=0&&
    BitConverter.ToInt32(dds,88)==32&&BitConverter.ToInt32(dds,20)==width*4;
   if(block>0||raw){
    int offset=128,w=width,h=height,mips=BitConverter.ToInt32(dds,28);
    int Size(int x,int y)=>raw?checked(x*y*4):checked(((x+3)/4)*((y+3)/4)*block);
    for(int level=1;level<mips&&Math.Max(w,h)>128;level++){
     offset+=Size(w,h);w=Math.Max(1,w/2);h=Math.Max(1,h/2);
    }
    int size=Size(w,h);
    if(offset>128&&offset<=dds.Length-size){
     using var stream=new MemoryStream();
     using var writer=new BinaryWriter(stream);
     writer.Write(dds,0,128);
     stream.Position=12;
     writer.Write(h);writer.Write(w);writer.Write(raw?w*4:size);
     stream.Position=28;writer.Write(1);
     stream.Position=108;writer.Write(0x1000);
     stream.Position=128;writer.Write(dds,offset,size);
     dds=stream.ToArray();
    }
   }
  }
  return dds.Length<=524288?new{width,height,dds}:null;
 }
 public static void Run(){Console.WriteLine("{\"ready\":\"kct-decode/6\"}");string line;while((line=Console.ReadLine())!=null){try{using var request=JsonDocument.Parse(line);var source=Path.GetFullPath(request.RootElement.GetProperty("source").GetString());var output=Path.GetFullPath(request.RootElement.GetProperty("output").GetString());Directory.CreateDirectory(output);request.RootElement.TryGetProperty("operation",out var operation);
 var operationName=operation.ValueKind==JsonValueKind.String?operation.GetString():null;
 if(operationName=="texture-swatch"){
  var swatch=TextureSwatch(source,request.RootElement.GetProperty("textureName").GetString());
  Console.WriteLine(JsonSerializer.Serialize(new{ok=true,swatch}));
  continue;
 }
 if(operationName=="texture-info"){
  TextureInfo(source,output);
  Console.WriteLine("{\"ok\":true}");
  continue;
 }
 if(operationName=="encode-ytd"){
  var name=Path.GetFileNameWithoutExtension(source);
  if(!name.EndsWith(".ytd",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Expected YTD XML");
  RpfManager.IsGen9=false;
  File.WriteAllBytes(Path.Combine(output,name),EncodeTextureDictionary(File.ReadAllText(source),Path.GetDirectoryName(source)));
  Console.WriteLine("{\"ok\":true}");
  continue;
 }
 if(operationName=="encode-ydd"){
  var name=Path.GetFileNameWithoutExtension(source);
  if(!name.EndsWith(".ydd",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Expected YDD XML");
  RpfManager.IsGen9=false;
  var originalModel=request.RootElement.TryGetProperty("originalModel",out var original)?Path.GetFullPath(original.GetString()):null;
  File.WriteAllBytes(Path.Combine(output,name),EncodeDrawableDictionary(File.ReadAllText(source),Path.GetDirectoryName(source),originalModel));
  Console.WriteLine("{\"ok\":true}");
  continue;
 }
 var bytes=File.ReadAllBytes(source);if(bytes.Length<8)throw new Exception("Truncated native file");var ext=Path.GetExtension(source).ToLowerInvariant();var version=BitConverter.ToUInt32(bytes,4);RpfManager.IsGen9=(ext==".ydd"&&version==159)||(ext==".ytd"&&version==5)||(ext==".yft"&&version==171);string xml;
 if(request.RootElement.TryGetProperty("preview",out var preview)){
  if(version!=165)throw new InvalidDataException("Direct preview requires a legacy YDD");
  RpfManager.IsGen9=false;var f=new YddFile();f.Load(bytes);PreviewGeometry.Write(f,output,preview);Console.WriteLine("{\"ok\":true}");continue;
 }
 if(ext==".ydd"){var f=new YddFile();f.Load(bytes);xml=SafeTextureXml.Ydd(f,output);}
 else if(ext==".ytd"){var f=new YtdFile();f.Load(bytes);xml=SafeTextureXml.Ytd(f,output);}
 else if(ext==".yft"){var f=new YftFile();f.Load(bytes);Safe(f.Fragment.Drawable?.ShaderGroup?.TextureDictionary?.Textures?.data_items);xml=SafeTextureXml.Yft(f,output);}
 else if(ext==".yld"){var f=new YldFile();RpfFile.LoadResourceFile(f,bytes,8);xml=YldXml.GetXml(f,output);}
 else if(ext==".ymt"){var f=new YmtFile();if(System.Text.Encoding.ASCII.GetString(bytes,0,4)=="RSC7")f.Load(bytes);else f.Load(bytes,new RpfBinaryFileEntry{Name=Path.GetFileName(source)});xml=MetaXml.GetXml(f,out var filename);}
 else throw new Exception("Unsupported decode file");
 File.WriteAllText(Path.Combine(output,Path.GetFileName(source)+".xml"),xml);Console.WriteLine("{\"ok\":true}");
 }catch(Exception error){Console.WriteLine(JsonSerializer.Serialize(new{ok=false,error=error.Message}));}}}
}
