using CodeWalker.GameFiles;
using System.Text.Json;

static class CreatureProbe{
 public static void Run(string game,string output){
  var found=new Dictionary<string,RpfFileEntry>(StringComparer.OrdinalIgnoreCase);
  void Walk(RpfFile archive){foreach(var entry in archive.AllEntries?.OfType<RpfFileEntry>()??Enumerable.Empty<RpfFileEntry>())if(entry.Name.Contains("creature",StringComparison.OrdinalIgnoreCase)||entry.Name.Equals("mp_f_freemode_01.ymt",StringComparison.OrdinalIgnoreCase)||entry.Name.Equals("mp_m_freemode_01.ymt",StringComparison.OrdinalIgnoreCase))found[entry.Name]=entry;foreach(var child in archive.Children??Enumerable.Empty<RpfFile>())Walk(child);}
  var archives=new[]{"common.rpf"}.Concat(Enumerable.Range(0,23).Select(i=>"x64"+(char)(97+i)+".rpf")).Append("update/update.rpf");
  foreach(var name in archives){var path=Path.Combine(game,name);if(!File.Exists(path))continue;var archive=new RpfFile(path,name);archive.ScanStructure(null,null);Walk(archive);}
  var report=new List<object>();
  foreach(var entry in found.Values){
   report.Add(new{entry.Name,entry.Path});
   if(!entry.Name.EndsWith(".ymt",StringComparison.OrdinalIgnoreCase))continue;
   var file=new YmtFile();file.Load(entry.File.ExtractFile(entry),entry);string name;
   File.WriteAllText(Path.Combine(output,entry.Name+".xml"),MetaXml.GetXml(file,out name));
  }
  File.WriteAllText(Path.Combine(output,"creatures.json"),JsonSerializer.Serialize(report,new JsonSerializerOptions{WriteIndented=true}));
  Console.WriteLine("Inspected "+found.Count+" local creature metadata files without modifying archives.");
 }
}
