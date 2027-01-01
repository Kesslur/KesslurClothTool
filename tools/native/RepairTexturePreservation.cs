#nullable enable
using CodeWalker.GameFiles;
using System.Xml;

static class RepairTexturePreservation
{
    public static YddFile Encode(string xml, string folder, string originalPath)
    {
        var document = new XmlDocument();
        document.LoadXml(xml);
        var drawables = document.DocumentElement!.SelectNodes("Item")!.Cast<XmlElement>().ToArray();
        var preserved = new Dictionary<int, List<Texture>>();
        YddFile? original = null;
        Dictionary<string, string>? aliases = null;

        for (int i = 0; i < drawables.Length; i++)
        {
            var entries = drawables[i].SelectNodes("ShaderGroup/TextureDictionary/Item")!.Cast<XmlElement>().ToArray();
            foreach (var entry in entries)
            {
                var filename = entry["FileName"]?.InnerText;
                if (string.IsNullOrEmpty(filename) || filename != Path.GetFileName(filename))
                    throw new InvalidDataException("Invalid embedded texture filename.");
                if (File.Exists(Path.Combine(folder, filename))) continue;

                if (original == null)
                {
                    original = new YddFile();
                    original.Load(File.ReadAllBytes(originalPath));
                    if (original.Drawables.Length != drawables.Length)
                        throw new InvalidDataException("The repair changed the drawable count.");
                    aliases = SafeTextureXml.Aliases(SafeTextureXml.Textures(original.Drawables).ToArray());
                }
                var name = entry["Name"]?.InnerText;
                var texture = original.Drawables[i].ShaderGroup?.TextureDictionary?.Textures?.data_items?
                    .SingleOrDefault(t => string.Equals(aliases!.GetValueOrDefault(t.Name ?? "", t.Name), name, StringComparison.OrdinalIgnoreCase));
                if (texture == null)
                    throw new InvalidDataException($"Could not recover embedded texture {name} from the original model.");

                if (!preserved.TryGetValue(i, out var list)) preserved[i] = list = [];
                texture.Name = name;
                texture.NameHash = JenkHash.GenHash(name?.ToLowerInvariant() ?? "");
                list.Add(texture);
                entry.ParentNode!.RemoveChild(entry);
            }
        }

        var result = XmlYdd.GetYdd(document, folder);
        foreach (var (index, textures) in preserved)
        {
            var shaders = result.DrawableDict.Drawables.data_items[index].ShaderGroup;
            shaders.TextureDictionary ??= new TextureDictionary();
            var entries = (shaders.TextureDictionary.Textures?.data_items ?? []).ToList();
            entries.AddRange(textures);
            shaders.TextureDictionary.BuildFromTextureList(entries);
            var recovered = textures.ToDictionary(t => t.Name, StringComparer.OrdinalIgnoreCase);
            foreach (var shader in shaders.Shaders?.data_items ?? [])
                foreach (var parameter in shader.ParametersList?.Parameters ?? [])
                    if (parameter.Data is TextureBase sampler && sampler.Name != null &&
                        recovered.TryGetValue(sampler.Name, out var texture))
                        parameter.Data = texture;
        }
        return result;
    }
}

