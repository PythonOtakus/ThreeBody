using System;
using System.Text.Json;

namespace ThreeBody.GameplayRules;

internal static class ProgressRules
{
    internal static string Evaluate(JsonElement r)
    {
        if (r.ValueKind != JsonValueKind.Object ||
            !r.TryGetProperty("text", out JsonElement textValue) ||
            textValue.ValueKind != JsonValueKind.String)
        {
            return "0|0";
        }

        string text = textValue.GetString() ?? string.Empty;
        if (text.Length == 0)
        {
            return "0|0";
        }

        int lastNumerator = -1;
        int lastDenominator = 0;

        for (int i = 0; i < text.Length; i++)
        {
            char c = text[i];
            if (c != '(' && c != '\uFF08')
            {
                continue;
            }

            if (TryParseProgress(text, i, out int numerator, out int denominator))
            {
                lastNumerator = numerator;
                lastDenominator = denominator;
            }
        }

        if (lastNumerator < 0)
        {
            return "0|0";
        }

        return lastNumerator.ToString(System.Globalization.CultureInfo.InvariantCulture)
            + "|"
            + lastDenominator.ToString(System.Globalization.CultureInfo.InvariantCulture);
    }

    private static bool TryParseProgress(string text, int openIndex, out int numerator, out int denominator)
    {
        const char OpenHalf = '(';
        const char CloseHalf = ')';
        const char OpenFull = '\uFF08';
        const char CloseFull = '\uFF09';

        numerator = 0;
        denominator = 0;

        int i = openIndex + 1;
        int digitStart = i;
        while (i < text.Length && IsAsciiDigit(text[i]))
        {
            if (i - digitStart >= 4)
            {
                return false;
            }

            numerator = numerator * 10 + (text[i] - '0');
            i++;
        }

        if (i == digitStart || i >= text.Length || text[i] != '/')
        {
            return false;
        }

        i++;
        digitStart = i;
        while (i < text.Length && IsAsciiDigit(text[i]))
        {
            if (i - digitStart >= 4)
            {
                return false;
            }

            denominator = denominator * 10 + (text[i] - '0');
            i++;
        }

        if (i == digitStart || denominator < 2 || denominator > 10 || numerator > denominator)
        {
            return false;
        }

        int extraCount = 0;
        while (i < text.Length)
        {
            char c = text[i];
            if (c == CloseHalf || c == CloseFull)
            {
                return true;
            }

            if (c == OpenHalf || c == OpenFull || extraCount >= 8)
            {
                return false;
            }

            extraCount++;
            i++;
        }

        return false;
    }

    private static bool IsAsciiDigit(char c)
    {
        return c >= '0' && c <= '9';
    }
}
