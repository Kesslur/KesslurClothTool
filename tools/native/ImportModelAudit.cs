using CodeWalker.GameFiles;
using System.Text.Json;

static class ImportModelAudit
{
    internal static void Run(string request, string output)
    {
        var results = new List<object>();
        foreach (var path in JsonSerializer.Deserialize<string[]>(File.ReadAllText(request)))
        {
            try
            {
                var model = new YddFile();
                model.Load(File.ReadAllBytes(path));
                var drawables = model.Drawables ?? [];
                var geometries = drawables.SelectMany(drawable => drawable.AllModels ?? [])
                    .SelectMany(mesh => mesh.Geometries ?? [])
                    .Where(geometry => geometry.IndexBuffer?.Indices is { Length: > 0 }).ToArray();
                var embedded = SafeTextureXml.Textures(drawables)
                    .Where(texture => texture.Data?.FullData is { Length: > 0 })
                    .Select(texture => texture.Name).ToHashSet(StringComparer.OrdinalIgnoreCase);
                var references = drawables.SelectMany(drawable => drawable.ShaderGroup?.Shaders?.data_items ?? [])
                    .SelectMany(shader => shader.ParametersList?.Parameters ?? [])
                    .Select(parameter => (parameter.Data as TextureBase)?.Name)
                    .Where(name => name != null && !embedded.Contains(name)).Distinct(StringComparer.OrdinalIgnoreCase);
                results.Add(new { placeholder = geometries.Length == 0 || geometries.All(IsPlaceholderGeometry), references });
            }
            catch (Exception error)
            {
                results.Add(new { placeholder = false, references = Array.Empty<string>(), error = error.Message });
            }
        }
        File.WriteAllText(Path.Combine(output, "import-models.json"), JsonSerializer.Serialize(results));
    }

    private static bool IsPlaceholderGeometry(DrawableGeometry geometry)
    {
        var indices = geometry.IndexBuffer.Indices;
        if (indices.Length is not (3 or 6 or 12)) return false;
        var buffer = geometry.VertexBuffer;
        var vertex = buffer?.Data1 ?? buffer?.Data2;
        var declaration = buffer?.Info;
        if (vertex?.VertexBytes == null || declaration == null ||
            declaration.GetComponentType((int)VertexSemantics.Position) != VertexComponentType.Float3)
            return false;
        int offset = declaration.GetComponentOffset((int)VertexSemantics.Position);
        var points = indices.Distinct().Select(index =>
        {
            int start = index * vertex.VertexStride + offset;
            return (X: BitConverter.ToSingle(vertex.VertexBytes, start),
                Y: BitConverter.ToSingle(vertex.VertexBytes, start + 4),
                Z: BitConverter.ToSingle(vertex.VertexBytes, start + 8));
        }).Distinct().ToArray();
        if (indices.Length == 3)
        {
            // This reserved-slot triangle is also used by add-on freemode packs.
            var template = new[] { (0.0026802f, 0.0011046f, 0.0062165f),
                (-0.0047502f, -0.002189f, -0.0031925f), (0.00207f, 0.0010844f, -0.003024f) };
            return points.Length == 3 && template.All(expected => points.Any(point =>
                Math.Abs(point.X - expected.Item1) < 0.00001f &&
                Math.Abs(point.Y - expected.Item2) < 0.00001f &&
                Math.Abs(point.Z - expected.Item3) < 0.00001f));
        }
        if (points.Length != 4) return false;
        var bounds = new[] {points.Select(p => p.X), points.Select(p => p.Y), points.Select(p => p.Z)}
            .Select(axis => (min: axis.Min(), max: axis.Max())).ToArray();
        // Reserved freemode slots use these small quads at fixed positions.
        // Require the complete template so real decals and low-detail meshes stay importable.
        bool Matches(float minX, float maxX, float minY, float maxY, float minZ, float maxZ)
        {
            var template = new[] {(minX, maxX), (minY, maxY), (minZ, maxZ)};
            return bounds.Zip(template).All(pair =>
                Math.Abs(pair.First.min - pair.Second.Item1) < 0.0001f &&
                Math.Abs(pair.First.max - pair.Second.Item2) < 0.0001f);
        }
        return Matches(-0.015136719f, 0.015136719f, 0, 0, 0.24609375f, 0.27636719f)
            || Matches(0.034179688f, 0.063964844f, 0.00390625f, 0.0043945312f, -0.015136719f, 0.015136719f)
            || Matches(0.07470703f, 0.10449219f, 0.0034179688f, 0.0034179688f, -0.015136719f, 0.015136719f);
    }
}
