using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Xml.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
public static class SafeTextureXml {
 public static string FileSafeName(string name){
  if(!string.IsNullOrWhiteSpace(name)&&name is not "." and not ".."&&name.Length<=180&&
     name.IndexOfAny(Path.GetInvalidFileNameChars())<0&&!name.Contains('/')&&!name.Contains('\\')&&
     !System.Text.RegularExpressions.Regex.IsMatch(name,@"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]) *(\.|$)",System.Text.RegularExpressions.RegexOptions.IgnoreCase))
   return name;
  return "texture_"+Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes((name??"").ToLowerInvariant()))).ToLowerInvariant();
 }
 internal static Dictionary<string,string> Aliases(Texture[] entries){
  var aliases=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
  var used=entries.Select(t=>t.Name??"").ToHashSet(StringComparer.OrdinalIgnoreCase);
  foreach(var texture in entries){
   string name=texture.Name??"",alias=FileSafeName(name);
   if(alias==name||aliases.ContainsKey(name))continue;
   while(!used.Add(alias))alias+="_";
   aliases.Add(name,alias);
  }
  return aliases;
 }
 internal static T WithSafeNames<T>(IEnumerable<Texture> textures,IEnumerable<Drawable> drawables,Func<T> action){
  var changes=new List<(TextureBase texture,string name)>();
  var entries=textures.ToArray();
  var aliases=Aliases(entries);
  if(aliases.Count==0)return action();
  void Rename(TextureBase texture){
   if(!aliases.TryGetValue(texture.Name??"",out var alias))return;
   changes.Add((texture,texture.Name));
   texture.Name=alias;
  }
  try{
   foreach(var texture in entries)Rename(texture);
   foreach(var drawable in drawables)
    foreach(var shader in drawable.ShaderGroup?.Shaders?.data_items??[])
     foreach(var parameter in shader.ParametersList?.Parameters??[])
      if(parameter.Data is TextureBase sampler)Rename(sampler);
   return action();
  }finally{foreach(var (texture,name) in changes)texture.Name=name;}
 }
 internal static IEnumerable<Texture> Textures(IEnumerable<Drawable> drawables)=>drawables.SelectMany(d=>d.ShaderGroup?.TextureDictionary?.Textures?.data_items??[]);
 static object Get(object value,string name)=>value?.GetType().GetProperty(name)?.GetValue(value)??value?.GetType().GetField(name)?.GetValue(value);
 static int Levels(Texture texture)=>Convert.ToInt32(Get(texture,"Levels"));
 static void SetLevels(Texture texture,object value){var property=texture.GetType().GetProperty("Levels");property.SetValue(texture,Convert.ChangeType(value,property.PropertyType));}
 static bool Supported(Texture texture)=>new[]{"D3DFMT_A8R8G8B8","D3DFMT_A8B8G8R8","D3DFMT_X8R8G8B8","D3DFMT_X8B8G8R8"}.Contains(texture.Format.ToString());
 public static byte[] Dds(Texture texture){try{return DDSIO.GetDDSFile(texture);}catch(Exception error)when((error.Message=="Invalid slice pitch."||error.Message=="Invalid row pitch.")&&Supported(texture)){return RawDds(texture);}}
 static byte[] RawDds(Texture texture){
  var data=Get(Get(texture,"Data"),"FullData")as byte[]??throw new Exception("Missing raw texture data");int width=texture.Width,height=texture.Height,levels=Levels(texture);if(width<1||height<1||levels<1||levels>32)throw new Exception("Invalid raw texture dimensions");long expected=0;int w=width,h=height;for(int level=0;level<levels;level++){expected+=(long)w*h*4;w=Math.Max(1,w/2);h=Math.Max(1,h/2);}if(data.LongLength<expected)throw new Exception("Truncated raw texture mip chain");
  using var stream=new MemoryStream();using var writer=new BinaryWriter(stream);writer.Write(0x20534444u);writer.Write(124u);writer.Write(0x100fu|(levels>1?0x20000u:0));writer.Write(height);writer.Write(width);writer.Write(width*4);writer.Write(0);writer.Write(levels);for(int i=0;i<11;i++)writer.Write(0);writer.Write(32u);bool alpha=texture.Format.ToString().Contains("A8"),rgba=texture.Format.ToString().Contains("B8G8R8");writer.Write(alpha?65u:64u);writer.Write(0);writer.Write(32);writer.Write(rgba?0x000000ffu:0x00ff0000u);writer.Write(0x0000ff00u);writer.Write(rgba?0x00ff0000u:0x000000ffu);writer.Write(alpha?0xff000000u:0u);writer.Write(levels>1?0x401008u:0x1000u);for(int i=0;i<4;i++)writer.Write(0);writer.Write(data,0,checked((int)expected));return stream.ToArray();
 }
 static string Export(IEnumerable<Texture> source,string folder,Func<string> emit){
  var changed=new List<(Texture texture,int levels)>();string xml;
  try{
   foreach(var texture in source??Array.Empty<Texture>())if(Supported(texture)){try{DDSIO.GetDDSFile(texture);}catch(Exception error)when((error.Message=="Invalid slice pitch."||error.Message=="Invalid row pitch.")){RawDds(texture);changed.Add((texture,Levels(texture)));SetLevels(texture,1);}}
   xml=emit();
  }finally{foreach(var entry in changed)SetLevels(entry.texture,entry.levels);}
  if(changed.Count==0)return xml;
  var doc=XDocument.Parse(xml);var byName=changed.GroupBy(e=>e.texture.Name,StringComparer.OrdinalIgnoreCase).ToDictionary(g=>g.Key,g=>g.Last(),StringComparer.OrdinalIgnoreCase);
  foreach(var node in doc.Descendants("Item")){var name=node.Element("Name")?.Value;if(name==null||node.Element("FileName")==null||!byName.TryGetValue(name,out var entry))continue;var levels=node.Element("MipLevels")??new XElement("MipLevels");if(levels.Parent==null)node.Add(levels);levels.SetAttributeValue("value",entry.levels);}
  var root=Path.GetFullPath(folder)+Path.DirectorySeparatorChar;
  foreach(var entry in changed){var path=Path.GetFullPath(Path.Combine(folder,entry.texture.Name+".dds"));if(!path.StartsWith(root,StringComparison.OrdinalIgnoreCase))throw new Exception("Unsafe texture path");File.WriteAllBytes(path,RawDds(entry.texture));}
  return doc.Declaration+Environment.NewLine+doc.ToString();
 }
 public static string Ydd(YddFile file,string folder){
  var drawables=file.Drawables??[];
  var textures=Textures(drawables);
  return WithSafeNames(textures,drawables,()=>Export(textures,folder,()=>YddXml.GetXml(file,folder)));
 }
 public static string Ytd(YtdFile file,string folder){
  var textures=file.TextureDict?.Textures?.data_items??[];
  return WithSafeNames(textures,[],()=>Export(textures,folder,()=>YtdXml.GetXml(file,folder)));
 }
 public static string Ydr(YdrFile file,string folder)=>Export(file.Drawable?.ShaderGroup?.TextureDictionary?.Textures?.data_items,folder,()=>YdrXml.GetXml(file,folder));
 public static string Yft(YftFile file,string folder)=>Export(file.Fragment.Drawable?.ShaderGroup?.TextureDictionary?.Textures?.data_items,folder,()=>YftXml.GetXml(file,folder));
}
