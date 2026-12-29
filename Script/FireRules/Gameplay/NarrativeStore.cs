using System;
using System.Buffers;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

#nullable enable
internal static class NarrativeStore
{
    private const int MaxHistoryCount = 30;

    internal static string Evaluate(JsonElement r,string? saved=null)
    {
        if (r.ValueKind != JsonValueKind.Object)
        {
            return "{}";
        }

        string mode = GetString(r, "mode");

        if (mode.Equals("append", StringComparison.OrdinalIgnoreCase))
        {
            return EvaluateAppend(r,saved);
        }

        if (mode.Equals("enqueue", StringComparison.OrdinalIgnoreCase))
        {
            return EvaluateEnqueue(r,saved);
        }

        if (mode.Equals("enqueueGroup", StringComparison.OrdinalIgnoreCase))
        {
            return EvaluateEnqueueGroup(r,saved);
        }

        if (mode.Equals("pop", StringComparison.OrdinalIgnoreCase))
        {
            return EvaluatePop(r,saved);
        }

        return "{}";
    }

    private static string EvaluateAppend(JsonElement r,string? saved)
    {
        var history = new List<string>();
        string snapshot = saved ?? GetString(r, "snapshot");

        if (!string.IsNullOrWhiteSpace(snapshot))
        {
            try
            {
                using JsonDocument document = JsonDocument.Parse(snapshot);
                if (document.RootElement.ValueKind == JsonValueKind.Array)
                {
                    foreach (JsonElement item in document.RootElement.EnumerateArray())
                    {
                        if (item.ValueKind == JsonValueKind.String)
                        {
                            history.Add(item.GetString() ?? string.Empty);
                        }
                    }
                }
            }
            catch (JsonException)
            {
                history.Clear();
            }
        }

        history.Add(GetString(r, "line"));

        if (history.Count > MaxHistoryCount)
        {
            history.RemoveRange(0, history.Count - MaxHistoryCount);
        }

        return SerializeHistory(history);
    }

    private static string EvaluateEnqueue(JsonElement r,string? saved)
    {
        Queue<(string Speaker, string Text, float Hold)> queue = ReadQueue(saved ?? GetString(r, "snapshot"));

        bool replace = false;
        if (r.TryGetProperty("replace", out JsonElement replaceElement)
            && (replaceElement.ValueKind == JsonValueKind.True || replaceElement.ValueKind == JsonValueKind.False))
        {
            replace = replaceElement.GetBoolean();
        }

        if (replace)
        {
            queue.Clear();
        }

        int added = 0;
        if (r.TryGetProperty("lines", out JsonElement linesElement)
            && linesElement.ValueKind == JsonValueKind.Array)
        {
            foreach (JsonElement line in linesElement.EnumerateArray())
            {
                if (line.ValueKind != JsonValueKind.Object)
                {
                    continue;
                }

                queue.Enqueue((GetString(line, "speaker"), GetString(line, "text"), line.GetProperty("hold").GetSingle()));
                added++;
            }
        }

        string snapshotJson = SerializeQueue(queue);
        return SerializeResult(snapshotJson, queue.Count, string.Empty, string.Empty, true, 0, added, 1);
    }

    // Dialogue groups now live in AdventureConfig. Resolve the group before enqueueing so
    // callers no longer pass line tables across the bridge.
    private static string EvaluateEnqueueGroup(JsonElement r,string? saved)
    {
        Queue<(string Speaker, string Text, float Hold)> queue = ReadQueue(saved ?? GetString(r, "snapshot"));

        bool replace = false;
        if (r.TryGetProperty("replace", out JsonElement replaceElement)
            && (replaceElement.ValueKind == JsonValueKind.True || replaceElement.ValueKind == JsonValueKind.False))
        {
            replace = replaceElement.GetBoolean();
        }

        string key = GetString(r, "key");
        if (!AdventureConfig.TryGetGroup(key, out System.Collections.Generic.List<AdventureLine> lines) || lines.Count == 0)
        {
            return SerializeResult(SerializeQueue(queue), queue.Count, string.Empty, string.Empty, true, 0, 0, 0);
        }

        int start = 0;
        if (r.TryGetProperty("start", out JsonElement startElement) &&
            startElement.ValueKind == JsonValueKind.Number && startElement.TryGetInt32(out int parsedStart) &&
            parsedStart > 0)
        {
            start = parsedStart;
        }

        if (replace)
        {
            queue.Clear();
        }

        int added = 0;
        for (int i = start; i < lines.Count; i++)
        {
            AdventureLine line = lines[i];
            queue.Enqueue((line.Speaker, line.Text, line.Hold));
            added++;
        }

        string snapshotJson = SerializeQueue(queue);
        return SerializeResult(snapshotJson, queue.Count, string.Empty, string.Empty, true, 0, added, 1);
    }

    private static string EvaluatePop(JsonElement r,string? saved)
    {
        Queue<(string Speaker, string Text, float Hold)> queue = ReadQueue(saved ?? GetString(r, "snapshot"));

        string speaker = string.Empty;
        string text = string.Empty;
        float hold = 0;
        bool ok = false;

        if (queue.Count > 0)
        {
            (speaker, text, hold) = queue.Dequeue();
            ok = true;
        }

        string snapshotJson = SerializeQueue(queue);
        return SerializeResult(snapshotJson, queue.Count, speaker, text, ok, hold, 0, 0);
    }

    private static Queue<(string Speaker, string Text, float Hold)> ReadQueue(string snapshot)
    {
        var queue = new Queue<(string Speaker, string Text, float Hold)>();

        if (string.IsNullOrWhiteSpace(snapshot))
        {
            return queue;
        }

        try
        {
            using JsonDocument document = JsonDocument.Parse(snapshot);
            if (document.RootElement.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in document.RootElement.EnumerateArray())
                {
                    if (item.ValueKind != JsonValueKind.Object)
                    {
                        continue;
                    }

                    queue.Enqueue((GetString(item, "speaker"), GetString(item, "text"), item.GetProperty("hold").GetSingle()));
                }
            }
        }
        catch (JsonException)
        {
            queue.Clear();
        }

        return queue;
    }

    private static string SerializeHistory(List<string> history)
    {
        var buffer = new ArrayBufferWriter<byte>();

        using (var writer = new Utf8JsonWriter(buffer))
        {
            writer.WriteStartArray();

            foreach (string item in history)
            {
                writer.WriteStringValue(item);
            }

            writer.WriteEndArray();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string SerializeQueue(Queue<(string Speaker, string Text, float Hold)> queue)
    {
        var buffer = new ArrayBufferWriter<byte>();

        using (var writer = new Utf8JsonWriter(buffer))
        {
            writer.WriteStartArray();

            foreach ((string speaker, string text, float hold) in queue)
            {
                writer.WriteStartObject();
                writer.WriteString("speaker", speaker);
                writer.WriteString("text", text);
                writer.WriteNumber("hold", hold);
                writer.WriteEndObject();
            }

            writer.WriteEndArray();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string SerializeResult(
        string snapshot,
        int count,
        string speaker,
        string text,
        bool ok, float hold = 0, int added = 0, int applied = 0)
    {
        var buffer = new ArrayBufferWriter<byte>();

        using (var writer = new Utf8JsonWriter(buffer))
        {
            writer.WriteStartObject();
            writer.WriteString("snapshot", snapshot);
            writer.WriteNumber("count", count);
            writer.WriteString("speaker", speaker);
            writer.WriteString("text", text);
                writer.WriteNumber("hold", hold);
            writer.WriteBoolean("ok", ok);
            writer.WriteNumber("added", added);
            writer.WriteNumber("applied", applied);
            writer.WriteEndObject();
        }

        return Encoding.UTF8.GetString(buffer.WrittenSpan);
    }

    private static string GetString(JsonElement obj, string propertyName)
    {
        if (obj.ValueKind == JsonValueKind.Object
            && obj.TryGetProperty(propertyName, out JsonElement element)
            && element.ValueKind == JsonValueKind.String)
        {
            return element.GetString() ?? string.Empty;
        }

        return string.Empty;
    }
}
