using CodeWalker.GameFiles;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

// Developer-only local inspection. Reads game archives; never changes them and
// never packages extracted shaders in the application distribution.
if(args.Length<2)throw new ArgumentException("Usage: ShaderProbe game-folder output-folder [shader.fxc ...]");
var game=Path.GetFullPath(args[0]);var output=Path.GetFullPath(args[1]);Directory.CreateDirectory(output);
GTA5Keys.LoadFromPath(game);
if(args.Length>2&&args[2]=="--creatures"){CreatureProbe.Run(game,output);return;}
var wanted=new HashSet<string>(new[]{"ped.fxc","ped_default.fxc","ped_alpha.fxc","normal_spec.fxc","ped_hair_cutout_alpha.fxc"},StringComparer.OrdinalIgnoreCase);
if(args.Length>2)wanted=new HashSet<string>(args.Skip(2),StringComparer.OrdinalIgnoreCase);
var catalog=new SortedDictionary<string,string>(StringComparer.OrdinalIgnoreCase);
var found=new Dictionary<string,RpfFileEntry>(StringComparer.OrdinalIgnoreCase);
void Walk(RpfFile rpf){foreach(var entry in rpf.AllEntries?.OfType<RpfFileEntry>()??Enumerable.Empty<RpfFileEntry>()){if(entry.Name.EndsWith(".fxc",StringComparison.OrdinalIgnoreCase))catalog[entry.Name]=entry.Path;if(wanted.Contains(entry.Name))found[entry.Name]=entry;}foreach(var child in rpf.Children??Enumerable.Empty<RpfFile>())Walk(child);}
foreach(var archive in new[]{"common.rpf","update/update.rpf"}){
 var path=Path.Combine(game,archive);if(!File.Exists(path))continue;
 var rpf=new RpfFile(path,archive);rpf.ScanStructure(null,null);Walk(rpf);
}
var reports=new List<object>();
File.WriteAllText(Path.Combine(output,"catalog.json"),JsonSerializer.Serialize(catalog,new JsonSerializerOptions{WriteIndented=true}));
foreach(var entry in found.Values){
 var bytes=entry.File.ExtractFile(entry);var fxc=new FxcFile();fxc.Load(bytes,entry);
 var name=Path.GetFileNameWithoutExtension(entry.Name);var folder=Path.Combine(output,name);Directory.CreateDirectory(folder);
 var xml=new StringBuilder("<Effects>\n");fxc.WriteXml(xml,1,null);xml.Append("</Effects>");File.WriteAllText(Path.Combine(folder,"metadata.xml"),xml.ToString());
 var shaders=new List<object>();
 foreach(var shader in (fxc.VertexShaders??Array.Empty<FxcShader>()).Concat(fxc.PixelShaders??Array.Empty<FxcShader>())){
  if(shader.ByteCode?.Length is not >0)continue;
  var safe=string.Concat(shader.Name.Select(c=>char.IsAsciiLetterOrDigit(c)||c=='_'?c:'_'));
  var assembly=Disassembler.Read(shader.ByteCode);File.WriteAllText(Path.Combine(folder,safe+".asm.txt"),assembly);
  shaders.Add(new{shader.Name,shader.Type,bytes=shader.ByteCode.Length,sha256=Convert.ToHexString(SHA256.HashData(shader.ByteCode)).ToLowerInvariant()});
 }
 reports.Add(new{name=entry.Name,path=entry.Path,sha256=Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant(),shaders});
}
if(reports.Count==0)throw new Exception("No requested local clothing shaders were found");
File.WriteAllText(Path.Combine(output,"index.json"),JsonSerializer.Serialize(reports,new JsonSerializerOptions{WriteIndented=true}));
Console.WriteLine("Inspected "+reports.Count+" local shader files without changing game archives.");

static class Disassembler{
 [DllImport("d3dcompiler_47.dll",CallingConvention=CallingConvention.StdCall)]static extern int D3DDisassemble(byte[] bytes,nuint length,uint flags,string comment,out nint blob);
 [UnmanagedFunctionPointer(CallingConvention.StdCall)]delegate nint Pointer(nint self);
 [UnmanagedFunctionPointer(CallingConvention.StdCall)]delegate nuint Size(nint self);
 [UnmanagedFunctionPointer(CallingConvention.StdCall)]delegate uint Release(nint self);
 public static string Read(byte[] bytes){
  Marshal.ThrowExceptionForHR(D3DDisassemble(bytes,(nuint)bytes.Length,0,null,out var blob));
  var table=Marshal.ReadIntPtr(blob);
  try{
   var pointer=Marshal.GetDelegateForFunctionPointer<Pointer>(Marshal.ReadIntPtr(table,3*nint.Size))(blob);
   var size=checked((int)Marshal.GetDelegateForFunctionPointer<Size>(Marshal.ReadIntPtr(table,4*nint.Size))(blob));
   var text=new byte[size];Marshal.Copy(pointer,text,0,size);return Encoding.UTF8.GetString(text).TrimEnd('\0');
  }finally{Marshal.GetDelegateForFunctionPointer<Release>(Marshal.ReadIntPtr(table,2*nint.Size))(blob);}
 }
}
