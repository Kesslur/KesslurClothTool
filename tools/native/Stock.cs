using CodeWalker.GameFiles;
using CodeWalker.Utils;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Security.Cryptography;
using System.Text;

static class StockTools {
 record Asset(string archive,string path,string name,string space,string rawName,string pack);
 static bool HasTextureData(Texture texture)=>texture?.Data?.FullData is {Length:>0}&&texture.Width>0&&texture.Height>0;
 static bool UsableTextureDictionary(RpfFileEntry entry){
  try{
   var file=new YtdFile();file.Load(entry.File.ExtractFile(entry),entry);
   var textures=file.TextureDict?.Textures?.data_items;
   return textures is {Length:>0}&&textures.All(HasTextureData);
  }catch(Exception error){
   Console.Error.WriteLine("Skipped unreadable stock texture dictionary "+entry.Name+": "+error.Message);
   return false;
  }
 }
 static void Walk(RpfFile file,List<RpfFileEntry> entries){if(file.AllEntries!=null)entries.AddRange(file.AllEntries.OfType<RpfFileEntry>());if(file.Children!=null)foreach(var child in file.Children)Walk(child,entries);}
 // OpenIV extended name tables store offsets in two-byte units.
 static void RestoreExtendedRpfNames(RpfFile archive,BinaryReader reader){
  if(archive.AllEntries==null)return;
  reader.BaseStream.Position=archive.StartPos+4;
  var entryCount=reader.ReadUInt32();
  var nameSizeAndFlags=reader.ReadUInt32();
  var encryption=reader.ReadUInt32();
  if((nameSizeAndFlags&0x10000000)!=0&&encryption==0x4E45504F){
   var nameSize=nameSizeAndFlags&0x0FFFFFFF;
   var start=archive.StartPos+16L+16L*entryCount;
   if(start+nameSize>reader.BaseStream.Length)throw new InvalidDataException("Invalid RPF name table.");
   reader.BaseStream.Position=start;
   var names=reader.ReadBytes(checked((int)nameSize));
   foreach(var entry in archive.AllEntries){
    var offset=2L*entry.NameOffset;
    if(offset>=names.Length)throw new InvalidDataException("Invalid RPF name offset.");
    var end=Array.IndexOf(names,(byte)0,(int)offset);
    if(end<0)throw new InvalidDataException("Unterminated RPF name.");
    entry.Name=Encoding.UTF8.GetString(names,(int)offset,end-(int)offset);
    entry.NameLower=entry.Name.ToLowerInvariant();
   }
  }
  if(archive.Children!=null)foreach(var child in archive.Children)RestoreExtendedRpfNames(child,reader);
 }
 static string ImportEntryPath(RpfFileEntry entry){
  var parts=new Stack<string>();
  for(RpfEntry current=entry;current!=null;current=current.Parent)
   if(!string.IsNullOrEmpty(current.Name))parts.Push(current.Name);
  return entry.File.Path+"\\"+string.Join("\\",parts);
 }
 static string Hash(string value)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(value))).ToLowerInvariant();
 static string UsableLod(RpfFileEntry entry,string component,bool bald){
  try{
   var model=new YddFile();model.Load(entry.File.ExtractFile(entry),entry);
   var levels=new[]{"High","Medium","Low","VeryLow"};
   var triangles=new int[levels.Length];
   foreach(var drawable in model.Drawables??Array.Empty<Drawable>()){
    var lod=drawable.DrawableModels;
    var groups=new[]{lod?.High,lod?.Med,lod?.Low,lod?.VLow};
    for(var i=0;i<groups.Length;i++)foreach(var part in groups[i]??Array.Empty<DrawableModel>())
     foreach(var geometry in part.Geometries??Array.Empty<DrawableGeometry>()){
      var indices=geometry.IndexBuffer?.Indices;
      var vertices=geometry.VertexData?.VertexBytes;
      var stride=geometry.VertexStride;
      if(indices==null||indices.Length%3!=0||indices.Any(index=>index>=geometry.VerticesCount)
       ||stride<12||vertices==null||vertices.Length<(long)geometry.VerticesCount*stride)continue;
      var valid=true;
      foreach(var index in indices){
       var offset=index*stride;
       if(!float.IsFinite(BitConverter.ToSingle(vertices,offset))||
          !float.IsFinite(BitConverter.ToSingle(vertices,offset+4))||
          !float.IsFinite(BitConverter.ToSingle(vertices,offset+8))){valid=false;break;}
      }
      if(!valid)continue;
      // Reserved slots can contain a large horizontal quad in place of clothing.
      if(geometry.VerticesCount==4&&indices.Length==6){
       var positions=Enumerable.Range(0,4).Select(v=>v*stride).ToArray();
       var x=positions.Select(offset=>BitConverter.ToSingle(vertices,offset)).ToArray();
       var y=positions.Select(offset=>BitConverter.ToSingle(vertices,offset+4)).ToArray();
       var z=positions.Select(offset=>BitConverter.ToSingle(vertices,offset+8)).ToArray();
       if(x.Max()-x.Min()>1f&&y.Max()-y.Min()>1f&&z.Max()-z.Min()<0.0001f)continue;
      }
      triangles[i]+=indices.Length/3;
     }
   }
   // Tiny flat meshes in full body slots are reserved drawables. Decals and props can legitimately be small.
   var minimum=component is "head" or "uppr" or "lowr" or "feet" or "hand" or "jbib" or "hair"?5:1;
   for(var i=0;i<levels.Length;i++)if(triangles[i]>=minimum)return levels[i];
   return bald?"High":null;
  }catch(Exception error){
   Console.Error.WriteLine("Skipped unreadable stock drawable "+entry.Name+": "+error.Message);
   return null;
  }
 }
 static RpfFile Open(string game,string relative){var root=Path.GetFullPath(game)+Path.DirectorySeparatorChar;var path=Path.GetFullPath(Path.Combine(game,relative));if(!path.StartsWith(root,StringComparison.OrdinalIgnoreCase))throw new Exception("Invalid game archive path");var file=new RpfFile(path,relative.Replace('/','\\'));file.ScanStructure(null,e=>Console.Error.WriteLine(e));return file;}
 public static void Run(string command,string input,string output){
  var game=input;JsonElement request=default;if(command is "stock-extract" or "stock-ped-template" or "stock-picker-catalog" or "stock-import-rpf"){request=JsonDocument.Parse(File.ReadAllText(input)).RootElement;game=request.GetProperty("game").GetString();}
  if(!string.IsNullOrEmpty(game))GTA5Keys.LoadFromPath(game);
  if(command=="stock-import-rpf"){
   var source=request.GetProperty("source").GetString();
   var context=request.GetProperty("context").GetString();
   var archive=new RpfFile(source,Path.GetFileName(context));
   archive.ScanStructure(null,error=>Console.Error.WriteLine(error));
   using var reader=new BinaryReader(File.OpenRead(source));
   RestoreExtendedRpfNames(archive,reader);
   var entries=new List<RpfFileEntry>();Walk(archive,entries);
   var freemode=new Regex(@"(?:^|[\\/])mp_[mf]_freemode_(?:01|[a-z0-9]+_[0-9]+)(?:[\\/^_.]|$)",RegexOptions.IgnoreCase);
   var clothing=new Regex(@"^(?:p_head|p_eyes|p_ears|p_lwrist|p_rwrist|head|berd|hair|uppr|lowr|hand|feet|teef|accs|task|decl|jbib)_(?:diff_)?\d{3,4}(?:_[^.]+)?\.(?:ydd|ytd|yld)$",RegexOptions.IgnoreCase);
   var manifest=new List<object>();
   long total=0;
   var buffer=new byte[1024*1024];
   foreach(var entry in entries.OfType<RpfResourceFileEntry>()){
    var entryPath=ImportEntryPath(entry);
    if(!freemode.IsMatch(context+"/"+entryPath)||!clothing.IsMatch(entry.Name.Split('^').Last()))continue;
    if(manifest.Count>=20000)throw new Exception("The RPF exceeds the clothing import limit.");
    var outputName=manifest.Count.ToString("D5");
    using var outputFile=new BinaryWriter(File.Create(Path.Combine(output,outputName)));
    outputFile.Write(0x37435352u);
    outputFile.Write(entry.Version);
    outputFile.Write((uint)entry.SystemFlags);
    outputFile.Write((uint)entry.GraphicsFlags);
    if(entry.IsEncrypted){
     var bytes=entry.File.ExtractFile(entry);
     if(bytes==null||bytes.Length==0)throw new InvalidDataException("Could not extract "+entry.Name);
     outputFile.Write(ResourceBuilder.Compress(bytes));
    }else{
     var start=entry.File.StartPos+512L*entry.FileOffset;
     if(entry.FileSize<=16||start+entry.FileSize>reader.BaseStream.Length)throw new InvalidDataException("Invalid RPF resource "+entry.Name);
     reader.BaseStream.Position=start+16;
     long remaining=entry.FileSize-16L;
     while(remaining>0){
      var count=(int)Math.Min(buffer.Length,remaining);
      reader.BaseStream.ReadExactly(buffer.AsSpan(0,count));
      outputFile.Write(buffer,0,count);
      remaining-=count;
     }
    }
    total+=outputFile.BaseStream.Length;
    if(total>100L*1024*1024*1024)throw new Exception("The RPF expands past the 100 GiB import limit.");
    manifest.Add(new{path=entryPath,file=outputName});
   }
   File.WriteAllText(Path.Combine(output,"clothing.json"),JsonSerializer.Serialize(manifest));
   return;
  }
  if(command=="stock-expressions"){
   var collections=new Dictionary<string,object>(StringComparer.OrdinalIgnoreCase);
   var archives=new List<string>{"x64c.rpf","x64w.rpf","update/update.rpf"};var dlcs=Path.Combine(game,"update","x64","dlcpacks");
   if(Directory.Exists(dlcs))archives.AddRange(Directory.GetDirectories(dlcs).Select(p=>"update/x64/dlcpacks/"+Path.GetFileName(p)+"/dlc.rpf"));
   foreach(var relative in archives){if(!File.Exists(Path.Combine(game,relative)))continue;var archive=Open(game,relative);var entries=new List<RpfFileEntry>();Walk(archive,entries);
    var metadata=new Dictionary<string,int[]>(StringComparer.OrdinalIgnoreCase);
    object Profile(string collection,int[] heels){
     var lifts=new Dictionary<int,double>();var variation=entries.FirstOrDefault(e=>e.Name.Equals(collection+".ymt",StringComparison.OrdinalIgnoreCase));
     if(variation!=null){var file=new YmtFile();file.Load(variation.File.ExtractFile(variation),variation);string filename;var document=System.Xml.Linq.XDocument.Parse(MetaXml.GetXml(file,out filename));
      foreach(var item in document.Root.Element("compInfos")?.Elements("Item")??Enumerable.Empty<System.Xml.Linq.XElement>()){
       if((string)item.Element("pedXml_compIdx")?.Attribute("value")!="6")continue;
       if(!int.TryParse((string)item.Element("pedXml_drawblIdx")?.Attribute("value"),out var index)||!heels.Contains(index))continue;
       var mods=((string)item.Element("pedXml_expressionMods")??"").Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
       if(mods.Length==5&&double.TryParse(mods[4],System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out var amount)&&double.IsFinite(amount)&&amount>=0&&amount<=5)lifts[index]=amount*.1;
      }
     }
     return new{drawables=heels,expression=4,lift=.1,lifts};
    }
    foreach(var entry in entries.Where(e=>e.Name.StartsWith("mp_creaturemetadata",StringComparison.OrdinalIgnoreCase)&&e.Name.EndsWith(".ymt",StringComparison.OrdinalIgnoreCase))){
     var file=new YmtFile();file.Load(entry.File.ExtractFile(entry),entry);string filename;var xml=System.Xml.Linq.XDocument.Parse(MetaXml.GetXml(file,out filename));
     int Number(System.Xml.Linq.XElement item,string name){var text=(string)item.Element(name)?.Attribute("value")??"-1";return text.StartsWith("0x")?Convert.ToInt32(text[2..],16):int.Parse(text);}
     var heels=xml.Root.Element("pedCompExpressions")?.Elements("Item").Where(item=>Number(item,"pedCompID")==6&&Number(item,"pedCompExpressionIndex")==4&&((string)item.Element("ids")??"").Split((char[])null,StringSplitOptions.RemoveEmptyEntries).Contains("28462")).Select(item=>Number(item,"pedCompVarIndex")).Where(index=>index>=0&&index<255).Distinct().ToArray()??Array.Empty<int>();
     metadata[Path.GetFileNameWithoutExtension(entry.Name)]=heels;
     if(entry.Name.Equals("mp_creaturemetadata.ymt",StringComparison.OrdinalIgnoreCase))collections["mp_f_freemode_01"]=Profile("mp_f_freemode_01",heels);
    }
    if(metadata.Count==0)continue;
    foreach(var entry in entries.Where(e=>e.Name.EndsWith(".meta",StringComparison.OrdinalIgnoreCase)&&(e.Name.Contains("shop",StringComparison.OrdinalIgnoreCase)||e.Name.Contains("apparel",StringComparison.OrdinalIgnoreCase)))){
     System.Xml.Linq.XDocument xml;try{using var stream=new MemoryStream(entry.File.ExtractFile(entry));xml=System.Xml.Linq.XDocument.Load(stream);}catch(System.Xml.XmlException){continue;}
     var root=xml.Root;if(root?.Name.LocalName!="ShopPedApparel"||(string)root.Element("pedName")!="mp_f_freemode_01")continue;
     var creature=(string)root.Element("creatureMetaData");if(creature==null||!metadata.TryGetValue(creature,out var heels))continue;
     var collection=(string)root.Element("fullDlcName");if(string.IsNullOrWhiteSpace(collection))continue;
     if(!collection.StartsWith("mp_f_freemode_01",StringComparison.OrdinalIgnoreCase))collection="mp_f_freemode_01_"+collection;
     collections[collection.ToLowerInvariant()]=Profile(collection,heels);
    }
   }
   File.WriteAllText(Path.Combine(output,"expressions.json"),JsonSerializer.Serialize(new{version=2,collections}));Console.WriteLine("Read local heel expression profiles: "+collections.Count);return;
  }
  if(command=="stock-weather"){
   foreach(var relative in new[]{"update/update.rpf","common.rpf"}){if(!File.Exists(Path.Combine(game,relative)))continue;var archive=Open(game,relative);var entries=new List<RpfFileEntry>();Walk(archive,entries);var entry=entries.FirstOrDefault(e=>e.Name.Equals("w_clear.xml",StringComparison.OrdinalIgnoreCase)&&e.Path.Contains("timecycle",StringComparison.OrdinalIgnoreCase));if(entry==null)continue;File.WriteAllBytes(Path.Combine(output,"w_clear.xml"),entry.File.ExtractFile(entry));File.WriteAllText(Path.Combine(output,"source.json"),JsonSerializer.Serialize(new{archive=relative,path=entry.Path}));break;}
   if(!File.Exists(Path.Combine(output,"w_clear.xml")))throw new Exception("CLEAR weather timecycle was not found in GTA V Legacy");
   var common=Open(game,"common.rpf");var commonEntries=new List<RpfFileEntry>();Walk(common,commonEntries);var time=commonEntries.FirstOrDefault(e=>e.Name.Equals("time.xml",StringComparison.OrdinalIgnoreCase)&&e.Path.Contains("gta5",StringComparison.OrdinalIgnoreCase));if(time==null)throw new Exception("GTA time sample definitions were not found");File.WriteAllBytes(Path.Combine(output,"time.xml"),time.File.ExtractFile(time));return;
  }

  if(command=="stock-ped-template"){
   var ped=request.GetProperty("ped").GetString();
   foreach(var relative in new[]{"update/update.rpf","common.rpf"}){var file=Open(game,relative);var entries=new List<RpfFileEntry>();Walk(file,entries);
    foreach(var entry in entries.Where(e=>e.Name is "peds.meta" or "peds.ymt")){var data=new PedsFile();data.Load(entry.File.ExtractFile(entry),entry);if(string.IsNullOrWhiteSpace(data.Xml))continue;var document=System.Xml.Linq.XDocument.Parse(data.Xml);var node=document.Root.Element("InitDatas")?.Elements("Item").FirstOrDefault(e=>string.Equals((string)e.Element("Name"),ped,StringComparison.OrdinalIgnoreCase));if(node==null)continue;var chosen=new System.Xml.Linq.XElement(node);document.Root.Element("InitDatas").RemoveNodes();document.Root.Element("InitDatas").Add(chosen);document.Save(Path.Combine(output,"peds-template.meta"));return;}
   }
   throw new Exception("The source ped was not found in local peds metadata");
  }
  if(command=="stock-overlay-catalog"){
   var archives=new List<string>{"x64v.rpf","x64w.rpf","update/update.rpf"};var dlcs=Path.Combine(game,"update","x64","dlcpacks");archives.AddRange(Directory.GetDirectories(dlcs).Select(p=>"update/x64/dlcpacks/"+Path.GetFileName(p)+"/dlc.rpf"));var found=new Dictionary<string,object>(StringComparer.OrdinalIgnoreCase);
   foreach(var relative in archives){var file=Open(game,relative);var entries=new List<RpfFileEntry>();Walk(file,entries);
    foreach(var entry in entries.Where(e=>e.Name.EndsWith(".ytd")&&(e.Path.ToLowerInvariant().Contains("ped_mp_overlay")||e.Name.StartsWith("mp_head_")||e.Name.StartsWith("mp_fm_")))){var asset=new Asset(relative,entry.Path,entry.Name,"overlay",entry.Name,relative);found[entry.Name]=new{id=Hash(relative+"|"+entry.Path),asset};}
   }
   File.WriteAllText(Path.Combine(output,"overlay-catalog.json"),JsonSerializer.Serialize(found.Values));Console.WriteLine("Overlay dictionaries: "+found.Count);return;
  }
  if(command=="stock-cloth-sample"){
   var archives=Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf").Concat(new[]{"update/update.rpf"}).ToList();var dlcs=Path.Combine(game,"update","x64","dlcpacks");
   archives.AddRange(Directory.GetDirectories(dlcs).Select(p=>"update/x64/dlcpacks/"+Path.GetFileName(p)+"/dlc.rpf"));
   foreach(var relative in archives){var archive=Open(game,relative);var entries=new List<RpfFileEntry>();Walk(archive,entries);var entry=entries.FirstOrDefault(e=>e.Name.EndsWith(".yld"));if(entry==null)continue;
    var file=new YldFile();file.Load(entry.File.ExtractFile(entry),entry);File.WriteAllBytes(Path.Combine(output,entry.Name),file.Save());File.WriteAllText(Path.Combine(output,entry.Name+".xml"),YldXml.GetXml(file,output));Console.WriteLine(entry.Path);return;
   }
   throw new Exception("No freemode cloth physics file was found");
  }
  if(command is "stock-catalog" or "stock-startup-catalog" or "stock-picker-catalog"){
   bool startup=command=="stock-startup-catalog", picker=command=="stock-picker-catalog";
   var pickerPrefix=picker?(request.GetProperty("gender").GetString()=="female"?"mp_f_":"mp_m_"):"";
   var pickerComponent=picker?request.GetProperty("component").GetString():"";
   var progressPath=Path.Combine(output,"wardrobe-progress.txt");
   var targets=new Dictionary<string,string[]>(StringComparer.OrdinalIgnoreCase){
    ["mp_m_freemode_01"]=new[]{"head:044","hair:000","uppr:015","jbib:000"},
    ["mp_f_freemode_01"]=new[]{"head:045","hair:000","uppr:015","jbib:000"},
    ["mp_m_freemode_01_mp_m_valentines_02"]=new[]{"lowr:001"},
    ["mp_m_freemode_01_male_apt01"]=new[]{"feet:001"},
    ["mp_f_freemode_01_female_apt01"]=new[]{"feet:001"},
    ["mp_f_freemode_01_female_freemode_beach"]=new[]{"jbib:002","lowr:001"},
   };
   var startupName=new Regex(@"^([a-z]+)_(?:diff_)?(\d{3,4})(?:_|\.)",RegexOptions.IgnoreCase);
   var archives=new List<string>{"x64v.rpf","x64w.rpf","update/update.rpf"};var dlcs=Path.Combine(game,"update","x64","dlcpacks");
   if(Directory.Exists(dlcs))archives.AddRange(Directory.GetDirectories(dlcs).Select(p=>"update/x64/dlcpacks/"+Path.GetFileName(p)+"/dlc.rpf").OrderBy(p=>Regex.Replace(p,@"\d+",m=>m.Value.PadLeft(6,'0'))));
   var assets=new Dictionary<string,Asset>(StringComparer.OrdinalIgnoreCase);
   var lods=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
   var badTextures=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
   var pattern=new Regex(@"^(p_head|p_eyes|p_ears|p_lwrist|p_rwrist|head|berd|hair|uppr|lowr|hand|feet|teef|accs|task|decl|jbib)_(\d{3,4})(?:_[ur])?\.ydd$",RegexOptions.IgnoreCase);
   var archiveCount=0;
   if(picker)File.WriteAllText(progressPath,$"0 {archives.Count}");
   foreach(var archive in archives){archiveCount++;
    if(picker)File.WriteAllText(progressPath,$"{archiveCount-1} {archives.Count}");
    if(!File.Exists(Path.Combine(game,archive)))continue;var file=Open(game,archive);var entries=new List<RpfFileEntry>();Walk(file,entries);var pack=archive.StartsWith("update/x64/")?archive.Split('/')[3]:archive=="x64v.rpf"?"Base game":archive=="x64w.rpf"?"Original DLC":"Title update";
    foreach(var entry in entries){if(!entry.Name.EndsWith(".ydd",StringComparison.OrdinalIgnoreCase)&&!entry.Name.EndsWith(".ytd",StringComparison.OrdinalIgnoreCase))continue;
     var name=entry.Name;var space=entry.Path.Split('\\').LastOrDefault(p=>(p.StartsWith("mp_m_freemode_01")||p.StartsWith("mp_f_freemode_01"))&&!p.Contains('.'));
     if(name.Contains('^')){space=name.Split('^')[0];name=name.Split('^').Last();}
     if(space==null||(!space.StartsWith("mp_m_freemode_01")&&!space.StartsWith("mp_f_freemode_01")))continue;
     if(picker&&(!space.StartsWith(pickerPrefix,StringComparison.OrdinalIgnoreCase)||
      (!name.StartsWith(pickerComponent+"_",StringComparison.OrdinalIgnoreCase)&&
       !(pickerComponent=="hair"&&name.StartsWith("head_",StringComparison.OrdinalIgnoreCase)))))continue;
     if(startup){
      if(!targets.TryGetValue(space,out var wanted))continue;
      var variant=startupName.Match(name);
      if(!variant.Success||!wanted.Contains(variant.Groups[1].Value+":"+variant.Groups[2].Value,StringComparer.OrdinalIgnoreCase))continue;
     }
     var key=space+"|"+name;
     assets[key]=new Asset(archive,entry.Path,space+"^"+name,space,name,pack);
     if(name.EndsWith(".ytd",StringComparison.OrdinalIgnoreCase)){
      if(UsableTextureDictionary(entry))badTextures.Remove(key);
      else badTextures.Add(key);
     }
     var match=pattern.Match(name);
     if(match.Success){
      var component=match.Groups[1].Value.ToLowerInvariant();
      var bald=component=="hair"&&int.Parse(match.Groups[2].Value)==0&&(space=="mp_m_freemode_01"||space=="mp_f_freemode_01");
      lods[key]=UsableLod(entry,component,bald);
     }
    }
    Console.WriteLine("Indexed "+pack);
   }
   var drawableTexture=new Regex(@"^(.+_diff_\d+_)",RegexOptions.IgnoreCase);
   var textureGroups=new Dictionary<string,bool>(StringComparer.OrdinalIgnoreCase);
   foreach(var asset in assets.Values.Where(a=>a.rawName.EndsWith(".ytd",StringComparison.OrdinalIgnoreCase))){
    var match=drawableTexture.Match(asset.rawName);
    if(!match.Success)continue;
    var group=asset.space+"|"+match.Groups[1].Value;
    textureGroups[group]=textureGroups.GetValueOrDefault(group)||!badTextures.Contains(asset.space+"|"+asset.rawName);
   }
   var models=new List<object>();
   foreach(var asset in assets.Values){var match=pattern.Match(asset.rawName);if(!match.Success)continue;var gender=asset.space.StartsWith("mp_f_")?"female":"male";var baseCollection=asset.space=="mp_"+(gender=="female"?"f":"m")+"_freemode_01"||asset.space=="mp_"+(gender=="female"?"f":"m")+"_freemode_01_p";var stamp=File.GetLastWriteTimeUtc(Path.Combine(game,asset.archive)).Ticks;
    var component=match.Groups[1].Value;
    var drawable=int.Parse(match.Groups[2].Value);
    var lod=lods[asset.space+"|"+asset.rawName];
    var textureGroup=asset.space+"|"+component+"_diff_"+drawable.ToString("D3")+"_";
    var texturesUsable=textureGroups.GetValueOrDefault(textureGroup,true);
    models.Add(new{id=Hash(asset.archive+"|"+asset.path+"|"+stamp),gender,component,drawable,collection=baseCollection?"Base game":asset.space,baseGame=baseCollection,lod,texturesUsable,asset});
   }
   File.WriteAllText(Path.Combine(output,startup?"stock-startup-catalog.json":picker?"stock-picker-catalog.json":"stock-catalog.json"),JsonSerializer.Serialize(new{format=startup?6:5,game,models,files=assets.Values.Where(a=>a.rawName.EndsWith(".ytd",StringComparison.OrdinalIgnoreCase)&&!badTextures.Contains(a.space+"|"+a.rawName)).ToArray()}));Console.WriteLine("Stock clothing models: "+models.Count+"; invalid texture dictionaries: "+badTextures.Count);
  }else if(command=="stock-extract"){
   var files=request.GetProperty("files").EnumerateArray().Select(e=>(source:JsonSerializer.Deserialize<Asset>(e.GetRawText()),expected:e.TryGetProperty("expectedTexture",out var texture)?texture.GetString():null)).ToArray();
   foreach(var group in files.GroupBy(f=>f.source.archive)){var archive=Open(game,group.Key);var entries=new List<RpfFileEntry>();Walk(archive,entries);var byPath=entries.ToDictionary(e=>e.Path,StringComparer.OrdinalIgnoreCase);
    foreach(var (source,expected) in group){if(Path.GetFileName(source.name)!=source.name||source.name.IndexOfAny(Path.GetInvalidFileNameChars())>=0)throw new Exception("Invalid stock asset name");if(!byPath.TryGetValue(source.path,out var entry))throw new Exception("Stock asset no longer exists; rescan the game");var bytes=entry.File.ExtractFile(entry);byte[] result;
     if(source.name.EndsWith(".ydd")){var file=new YddFile();file.Load(bytes,entry);result=file.Save();}else if(source.name.EndsWith(".ytd")){var file=new YtdFile();file.Load(bytes,entry);if(expected!=null&&!(file.TextureDict?.Textures?.data_items??[]).Any(t=>HasTextureData(t)&&string.Equals(t.Name,expected,StringComparison.OrdinalIgnoreCase)))continue;result=file.Save();}else throw new Exception("Unsupported stock file");
     File.WriteAllBytes(Path.Combine(output,source.name),result);
    }
   }
  }
 }
}
