using System;
using System.Collections.Generic;

namespace ThreeBody.GameplayRules;

public static class GmRules
{
    public static int[] Filter(string[] labels, string[] commands, int[] candidates, string query)
    {
        if (labels == null || commands == null || candidates == null)
        {
            return Array.Empty<int>();
        }

        string[] terms = query == null
            ? Array.Empty<string>()
            : query.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);

        List<int> matches = new List<int>();

        for (int c = 0; c < candidates.Length; c++)
        {
            int index = candidates[c];
            if (index < 0 || index >= labels.Length || index >= commands.Length)
            {
                continue;
            }

            string command = commands[index];
            string extras;
            switch (command)
            {
                case "tp lake":
                    extras = Loc.Get("GmRules.394");
                    break;
                case "tp crew":
                    extras = Loc.Get("GmRules.395");
                    break;
                case "tp bob":
                    extras = Loc.Get("GmRules.396");
                    break;
                case "tp gate":
                    extras = Loc.Get("GmRules.397");
                    break;
                case "tp fire":
                    extras = Loc.Get("GmRules.398");
                    break;
                case "lock":
                    extras = Loc.Get("GmRules.399");
                    break;
                default:
                    extras = string.Empty;
                    break;
            }

            string text = string.Concat(labels[index], " gm ", command);
            if (extras.Length > 0)
            {
                text = string.Concat(text, " ", extras);
            }

            bool allHit = true;
            for (int t = 0; t < terms.Length; t++)
            {
                if (text.IndexOf(terms[t], StringComparison.OrdinalIgnoreCase) < 0)
                {
                    allHit = false;
                    break;
                }
            }

            if (allHit)
            {
                matches.Add(index);
            }
        }

        return matches.ToArray();
    }

    public static int[] Touch(int[] recent, int index, int limit)
    {
        if (limit <= 0)
        {
            return Array.Empty<int>();
        }

        List<int> result = new List<int>();
        HashSet<int> seen = new HashSet<int>();

        result.Add(index);
        seen.Add(index);

        if (recent != null)
        {
            for (int i = 0; i < recent.Length && result.Count < limit; i++)
            {
                int item = recent[i];
                if (seen.Add(item))
                {
                    result.Add(item);
                }
            }
        }

        return result.ToArray();
    }
    internal static int[] Toggle(int[] indices, int index, int actionCount)
    {
        long exclusiveUpper = (long)actionCount - 1;
        var favorites = new List<int>();

        if (indices != null)
        {
            foreach (int current in indices)
            {
                if (current < 0 || current >= exclusiveUpper || favorites.Contains(current))
                {
                    continue;
                }

                favorites.Add(current);
            }
        }

        if (index < 0 || index >= exclusiveUpper)
        {
            return favorites.ToArray();
        }

        if (!favorites.Remove(index))
        {
            favorites.Insert(0, index);
        }

        return favorites.ToArray();
    }
}
