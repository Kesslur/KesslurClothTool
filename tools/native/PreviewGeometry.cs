using System.Text;
using System.Text.Json;
using CodeWalker.GameFiles;

// Emits the same little-endian preview packet consumed by the existing renderer.
// Layouts outside the verified legacy subset continue through the XML decoder.
public static class PreviewGeometry
{
    private static readonly (VertexSemantics Channel, string Name, int Width)[] Channels =
    {
        (VertexSemantics.Position, "positions", 3), (VertexSemantics.Normal, "normals", 3),
        (VertexSemantics.TexCoord0, "uvs", 2), (VertexSemantics.TexCoord1, "uvs1", 2),
        (VertexSemantics.TexCoord2, "uvs2", 2), (VertexSemantics.Tangent, "tangents", 4),
        (VertexSemantics.Colour0, "gtaColour0", 4), (VertexSemantics.Colour1, "gtaColour1", 4),
        (VertexSemantics.BlendWeights, "weights", 4), (VertexSemantics.BlendIndices, "joints", 4),
    };

    public static void Write(YddFile file, string output, JsonElement request)
    {
        var drawables = file.Drawables ?? [];
        SafeTextureXml.WithSafeNames(SafeTextureXml.Textures(drawables), drawables, () =>
        {
            WritePacket(file, output, request);
            return true;
        });
    }

    private static void WritePacket(YddFile file, string output, JsonElement request)
    {
        string component = request.GetProperty("component").GetString();
        string requestedLod = request.GetProperty("lod").GetString();
        var target = request.GetProperty("bones").EnumerateArray().ToArray();
        var byName = new Dictionary<string, int>();
        var byTag = new Dictionary<int, int>();
        for (int index = 0; index < target.Length; index++)
        {
            byName[target[index].GetProperty("name").GetString()] = index;
            byTag[target[index].GetProperty("tag").GetInt32()] = index;
        }

        using var bytes = new MemoryStream();
        using var writer = new BinaryWriter(bytes);
        var buffers = new List<object>();
        var meshes = new List<Dictionary<string, object>>();
        object Buffer(string type, int count, Action write)
        {
            while (bytes.Position % 4 != 0) writer.Write((byte)0);
            int index = buffers.Count;
            buffers.Add(new { type, offset = bytes.Position, count });
            write();
            return new Dictionary<string, int> { ["$buffer"] = index };
        }

        var drawables = file.DrawableDict?.Drawables?.data_items ?? Array.Empty<Drawable>();
        if (drawables.Length == 0) throw new InvalidDataException("No drawable preview geometry");
        for (int di = 0; di < drawables.Length; di++)
        {
            var drawable = drawables[di];
            var block = drawable.DrawableModels;
            var levels = new[] { ("High", block?.High), ("Medium", block?.Med), ("Low", block?.Low), ("VeryLow", block?.VLow) };
            var (lod, models) = levels.FirstOrDefault(level => level.Item1 == requestedLod && level.Item2?.Length > 0);
            if (models == null) (lod, models) = levels.FirstOrDefault(level => level.Item2?.Length > 0);
            if (models == null) continue;
            var bones = drawable.Skeleton?.Bones?.Items ?? Array.Empty<Bone>();
            var mappedBones = bones.Select(bone => byTag.TryGetValue(bone.Tag, out int index) ? index : byName.GetValueOrDefault(bone.Name ?? "", -1)).ToArray();
            var previewBones = (int[])mappedBones.Clone();
            for (int index = 0; index < bones.Length; index++)
            {
                if (mappedBones[index] >= 0) continue;
                int parent = bones[index].ParentIndex;
                // Resolve against exact mappings so a cycle cannot borrow another fallback.
                for (int depth = 0; depth < bones.Length && parent >= 0 && parent < bones.Length; depth++)
                {
                    if (mappedBones[parent] >= 0)
                    {
                        previewBones[index] = mappedBones[parent];
                        break;
                    }
                    parent = bones[parent].ParentIndex;
                }
            }
            var shaders = drawable.ShaderGroup?.Shaders?.data_items ?? Array.Empty<ShaderFX>();
            var shaderXml = new Dictionary<int, string>();
            for (int mi = 0; mi < models.Length; mi++)
            {
                var geometries = models[mi].Geometries ?? Array.Empty<DrawableGeometry>();
                for (int gi = 0; gi < geometries.Length; gi++)
                {
                    var geometry = geometries[gi];
                    var indices = geometry.IndexBuffer?.Indices;
                    if (indices == null || indices.Length == 0) continue;
                    var vertex = geometry.VertexBuffer?.Data1 ?? geometry.VertexBuffer?.Data2;
                    var declaration = geometry.VertexBuffer?.Info;
                    int count = vertex?.VertexCount ?? 0;
                    if (count <= 0 || declaration == null || vertex.VertexBytes == null || indices.Any(index => index >= count))
                        throw new InvalidDataException("Invalid preview vertex buffer");

                    var mesh = new Dictionary<string, object>
                    {
                        ["name"] = $"clothing.ydd.xml:{di}:{mi}:{gi}", ["source"] = new[] { di, mi, gi },
                        ["component"] = component, ["lod"] = lod, ["gtaColourEncoding"] = "byte",
                        ["colour"] = component is "head" or "uppr" or "hand" or "teef" ? "#dfbd9e" : "#6b7174",
                        ["clothBindings"] = null, ["joints"] = Array.Empty<int>(), ["weights"] = Array.Empty<float>(),
                    };
                    foreach (var (channel, name, width) in Channels)
                    {
                        int attribute = (int)channel;
                        if ((declaration.Flags & (1u << attribute)) == 0)
                        {
                            if (name is not ("joints" or "weights")) mesh[name] = null;
                            continue;
                        }
                        if (name is "joints" or "weights") continue;
                        var type = declaration.GetComponentType(attribute);
                        bool supported = width switch
                        {
                            2 => type == VertexComponentType.Float2,
                            3 => type == VertexComponentType.Float3,
                            4 => type is VertexComponentType.Float4 or VertexComponentType.Colour or VertexComponentType.UByte4,
                            _ => false,
                        };
                        if (!supported) throw new InvalidDataException("Unsupported direct-preview channel");
                        int offset = declaration.GetComponentOffset(attribute);
                        mesh[name] = Buffer("f32", count * width, () =>
                        {
                            for (int i = 0; i < count; i++)
                            {
                                int start = i * vertex.VertexStride + offset;
                                for (int axis = 0; axis < width; axis++)
                                {
                                    float value = type is VertexComponentType.Colour or VertexComponentType.UByte4
                                        ? vertex.VertexBytes[start + axis] : BitConverter.ToSingle(vertex.VertexBytes, start + axis * 4);
                                    if (!float.IsFinite(value)) throw new InvalidDataException("Non-finite preview vertex");
                                    writer.Write(value);
                                }
                            }
                        });
                    }
                    if (mesh["positions"] == null) throw new InvalidDataException("Missing preview positions");
                    bool rigidProp = component.StartsWith("p_", StringComparison.Ordinal) && (bones.Length == 0 || models[mi].HasSkin == 0);
                    if (!rigidProp && target.Length > 0)
                        WriteSkin(vertex, declaration, geometry.BoneIds, previewBones, target.Length, byTag.GetValueOrDefault(0), mesh, writer, Buffer);
                    mesh["indices"] = Buffer("u16", indices.Length, () => { foreach (ushort index in indices) writer.Write(index); });
                    if (geometry.ShaderID < shaders.Length && !shaderXml.ContainsKey(geometry.ShaderID))
                    {
                        var shader = new StringBuilder("<Item>");
                        shaders[geometry.ShaderID].WriteXml(shader, 0);
                        shader.Append("</Item>");
                        shaderXml[geometry.ShaderID] = shader.ToString();
                    }
                    mesh["_shader"] = shaderXml.GetValueOrDefault(geometry.ShaderID);
                    meshes.Add(mesh);
                }
            }
        }

        if (meshes.Count == 0) throw new InvalidDataException("No renderable preview geometry");
        foreach (var drawable in drawables)
        foreach (var texture in drawable.ShaderGroup?.TextureDictionary?.Textures?.data_items ?? Array.Empty<Texture>())
        {
            string name = texture.Name;
            if (string.IsNullOrEmpty(name) || name is "." or ".." || name.Length > 180 || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                throw new InvalidDataException("Invalid embedded texture name");
            File.WriteAllBytes(Path.Combine(output, name + ".dds"), SafeTextureXml.Dds(texture));
        }
        byte[] metadata = JsonSerializer.SerializeToUtf8Bytes(new { version = 1, buffers, document = meshes });
        using var packet = new BinaryWriter(File.Create(Path.Combine(output, "geometry.bin")));
        packet.Write(new byte[] { 75, 67, 84, 80 });
        packet.Write(1);
        packet.Write(metadata.Length);
        packet.Write(checked((int)bytes.Length));
        packet.Write(metadata);
        for (int i = metadata.Length; i % 4 != 0; i++) packet.Write((byte)0);
        bytes.WriteTo(packet.BaseStream);
    }

    private static void WriteSkin(VertexData vertex, VertexDeclaration layout, ushort[] palette, int[] sourceBones,
        int targetCount, int rootJoint, Dictionary<string, object> mesh, BinaryWriter writer, Func<string, int, Action, object> buffer)
    {
        int weightsChannel = (int)VertexSemantics.BlendWeights, jointsChannel = (int)VertexSemantics.BlendIndices;
        uint flags = (1u << weightsChannel) | (1u << jointsChannel);
        if ((layout.Flags & flags) == 0) return;
        if ((layout.Flags & flags) != flags || layout.GetComponentType(weightsChannel) is not (VertexComponentType.UByte4 or VertexComponentType.Colour)
            || layout.GetComponentType(jointsChannel) is not (VertexComponentType.UByte4 or VertexComponentType.Colour))
            throw new InvalidDataException("Unsupported direct-preview skin channels");
        int weightsOffset = layout.GetComponentOffset(weightsChannel), jointsOffset = layout.GetComponentOffset(jointsChannel);
        int count = vertex.VertexCount;
        ushort[] joints = new ushort[count * 4];
        float[] weights = new float[count * 4];
        for (int i = 0; i < count; i++)
        {
            int row = i * vertex.VertexStride;
            if (vertex.VertexBytes[row + jointsOffset + 2] == 255) throw new InvalidDataException("Cloth skin requires the XML decoder");
            int vertexStart = i * 4;
            int total = 0, surviving = 0;
            for (int axis = 0; axis < 4; axis++) total += vertex.VertexBytes[row + weightsOffset + axis];
            for (int axis = 0; axis < 4; axis++)
            {
                int weight = total > 0 ? vertex.VertexBytes[row + weightsOffset + axis] : axis == 0 ? 1 : 0;
                int joint = vertex.VertexBytes[row + jointsOffset + axis];
                if (palette != null && joint < palette.Length) joint = palette[joint];
                if (joint < sourceBones.Length) joint = sourceBones[joint];
                bool valid = joint >= 0 && joint < targetCount;
                joints[vertexStart + axis] = valid ? checked((ushort)joint) : (ushort)0;
                weights[vertexStart + axis] = valid ? weight : 0;
                if (valid) surviving += weight;
            }
            if (surviving == 0)
            {
                joints.AsSpan(vertexStart, 4).Clear();
                joints[vertexStart] = checked((ushort)rootJoint);
                weights[vertexStart] = 1;
                continue;
            }
            for (int axis = 0; axis < 4; axis++)
                weights[vertexStart + axis] = (float)((double)weights[vertexStart + axis] / surviving);
        }
        mesh["joints"] = buffer("u16", joints.Length, () => { foreach (ushort joint in joints) writer.Write(joint); });
        mesh["weights"] = buffer("f32", weights.Length, () => { foreach (float weight in weights) writer.Write(weight); });
    }
}
