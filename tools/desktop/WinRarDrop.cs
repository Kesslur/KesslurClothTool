using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;

internal static class WinRarDrop
{
    const long FileLimit = 16 * 1024 * 1024;
    const long BatchLimit = 128 * 1024 * 1024;
    static readonly Regex FolderName = new(@"^Rar\$DRa(\d+)\.\d+$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    static readonly HashSet<string> Extensions = new(StringComparer.OrdinalIgnoreCase) { ".png", ".jpg", ".jpeg", ".webp", ".dds" };

    static bool IsLeaf(string name) => !string.IsNullOrWhiteSpace(name) && name is not "." and not ".." &&
        name == Path.GetFileName(name) && name.IndexOfAny(Path.GetInvalidFileNameChars()) < 0;

    internal static async Task<(string Name, byte[] Bytes)[]?> Read((string Name, long Size)[] files, string[] folders)
    {
        if (files.Length + folders.Length < 1 ||
            (files.Length > 0 && folders.Length > 0) ||
            folders.Any(name => !IsLeaf(name)) ||
            files.Any(file => !IsLeaf(file.Name) || !Extensions.Contains(Path.GetExtension(file.Name)) || file.Size < 0 || file.Size > FileLimit) ||
            files.Select(file => file.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count() != files.Length)
            return null;

        var minimumTime = DateTime.UtcNow.AddSeconds(-20);
        var processes = new HashSet<int>();
        foreach (var process in Process.GetProcessesByName("WinRAR"))
        {
            using (process) processes.Add(process.Id);
        }
        if (processes.Count == 0) return null;

        return await Task.Run(async () =>
        {
            var options = new EnumerationOptions { RecurseSubdirectories = true, MaxRecursionDepth = 16, IgnoreInaccessible = true, AttributesToSkip = FileAttributes.ReparsePoint };
            string? previousFolderSnapshot = null;
            for (int attempt = 0; attempt < 10; attempt++)
            {
                var candidates = new DirectoryInfo(Path.GetTempPath()).EnumerateDirectories("Rar$DRa*")
                    .Where(folder =>
                    {
                        var match = FolderName.Match(folder.Name);
                        return match.Success && int.TryParse(match.Groups[1].Value, out var pid) && processes.Contains(pid) &&
                            folder.CreationTimeUtc >= minimumTime && (folder.Attributes & FileAttributes.ReparsePoint) == 0;
                    }).OrderByDescending(folder => folder.CreationTimeUtc).ToArray();

                // Only the newest staging directory belongs to the drop in progress.
                if (candidates.FirstOrDefault() is DirectoryInfo stage)
                {
                    try
                    {
                        FileInfo?[] selected;
                        if (folders.Length > 0)
                        {
                            var roots = stage.EnumerateDirectories("*", new EnumerationOptions { AttributesToSkip = FileAttributes.ReparsePoint })
                                .ToLookup(folder => folder.Name, StringComparer.OrdinalIgnoreCase);
                            if (folders.Any(name => roots[name].Count() != 1))
                            {
                                await Task.Delay(200);
                                continue;
                            }
                            selected = folders.SelectMany(name => roots[name].Single().EnumerateFiles("*", options))
                                .Where(file => Extensions.Contains(file.Extension))
                                .OrderBy(file => file.FullName, StringComparer.OrdinalIgnoreCase).ToArray();
                            var snapshot = string.Join("\n", selected.Select(file => file!.FullName + ":" + file.Length));
                            if (snapshot != previousFolderSnapshot)
                            {
                                previousFolderSnapshot = snapshot;
                                await Task.Delay(200);
                                continue;
                            }
                        }
                        else
                        {
                            var matches = stage.EnumerateFiles("*", options)
                                .Where(file => files.Any(expected => string.Equals(expected.Name, file.Name, StringComparison.OrdinalIgnoreCase)))
                                .ToLookup(file => file.Name, StringComparer.OrdinalIgnoreCase);
                            selected = files.Select(file => matches[file.Name].Count() == 1 ? matches[file.Name].First() : null).ToArray();
                        }
                        if (selected.Length > 0 && selected.Select((file, index) => file != null && file.Length is > 0 and <= FileLimit &&
                            (folders.Length > 0 || files[index].Size == 0 || file.Length == files[index].Size)).All(valid => valid) &&
                            selected.Sum(file => file!.Length) <= BatchLimit)
                        {
                            var data = new (string Name, byte[] Bytes)[selected.Length];
                            for (int index = 0; index < selected.Length; index++)
                            {
                                var file = selected[index]!;
                                using var stream = new FileStream(file.FullName, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete, 65536, true);
                                if (stream.Length != file.Length) throw new IOException("The extracted texture is still changing.");
                                var bytes = new byte[(int)stream.Length];
                                await stream.ReadExactlyAsync(bytes);
                                data[index] = (file.Name, bytes);
                            }
                            return data;
                        }
                    }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                }
                await Task.Delay(200);
            }
            return null;
        });
    }
}
