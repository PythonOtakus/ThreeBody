using System;
using EpicGames.UHT.Types;
using UnrealSharpManagedGlue.Attributes;
using UnrealSharpManagedGlue.SourceGeneration;
using UnrealSharpManagedGlue.Utilities;
using UnrealSharpManagedGlue.Tooltip;

namespace UnrealSharpManagedGlue.Exporters;

public static class EnumExporter
{
    public static void ExportEnum(UhtEnum enumObj)
    {
        GeneratorStringBuilder stringBuilder = new GeneratorStringBuilder();
        
        stringBuilder.StartGlueFile(enumObj);
        stringBuilder.AppendTooltip(enumObj);
        
        AttributeBuilder attributeBuilder = new AttributeBuilder(enumObj);
        attributeBuilder.Finish();
        
        stringBuilder.AppendLine(attributeBuilder.ToString());
        
        string underlyingType = UnderlyingEnumTypeToString(enumObj.UnderlyingType);
        stringBuilder.DeclareType(enumObj, "enum", enumObj.GetStructName(), underlyingType, isPartial: false);
        
        int enumValuesCount = enumObj.EnumValues.Count;
        long lastValue = 0;
        bool hasLastValue = false;
        long maxValue = UnderlyingEnumMaxValue(enumObj.UnderlyingType);
        for (int i = 0; i < enumValuesCount; i++)
        {
            UhtEnumValue enumValue = enumObj.EnumValues[i];

            string toolTip = enumObj.GetMetadata("Tooltip", i);
            stringBuilder.AppendTooltip(toolTip);
            
            string cleanValueName = ScriptGeneratorUtilities.GetCleanEnumValueName(enumObj, enumValue);
            string value;
            if (enumValue.Value == -1)
            {
                // UHT reports -1 when an enumerator initializer is not a numeric literal (e.g. `Default = Auto`).
                // UnrealSharp normally leaves the value implicit so C# increments it; if that increment would
                // overflow the underlying type (e.g. byte after 255), reuse the previous value to keep valid,
                // value-compatible C# glue instead of emitting an overflowing implicit enumerator.
                if (hasLastValue && lastValue >= maxValue)
                {
                    value = $" = {lastValue},";
                }
                else
                {
                    value = ",";
                    if (hasLastValue)
                    {
                        ++lastValue;
                    }
                    else
                    {
                        lastValue = 0;
                        hasLastValue = true;
                    }
                }
            }
            else
            {
                value = $" = {enumValue.Value},";
                lastValue = enumValue.Value;
                hasLastValue = true;
            }
            
            stringBuilder.AppendLine($"{cleanValueName}{value}");
        }
        
        stringBuilder.CloseBrace();
        stringBuilder.EndGlueFile(enumObj);
        
        FileExporter.SaveGlueToDisk(enumObj, stringBuilder);
    }

    private static long UnderlyingEnumMaxValue(UhtEnumUnderlyingType underlyingType)
    {
        return underlyingType switch
        {
            UhtEnumUnderlyingType.Unspecified => int.MaxValue,
            UhtEnumUnderlyingType.Uint8 => byte.MaxValue,
            UhtEnumUnderlyingType.Int8 => sbyte.MaxValue,
            UhtEnumUnderlyingType.Uint16 => ushort.MaxValue,
            UhtEnumUnderlyingType.Int16 => short.MaxValue,
            UhtEnumUnderlyingType.Int => int.MaxValue,
            UhtEnumUnderlyingType.Int32 => int.MaxValue,
            UhtEnumUnderlyingType.Uint32 => uint.MaxValue,
            UhtEnumUnderlyingType.Int64 => long.MaxValue,
            UhtEnumUnderlyingType.Uint64 => long.MaxValue,
            _ => long.MaxValue
        };
    }

    private static string UnderlyingEnumTypeToString(UhtEnumUnderlyingType underlyingType)
    {
        return underlyingType switch
        {
            UhtEnumUnderlyingType.Unspecified => "",
            UhtEnumUnderlyingType.Uint8 => "byte",
            UhtEnumUnderlyingType.Int8 => "sbyte",
            UhtEnumUnderlyingType.Int16 => "short",
            UhtEnumUnderlyingType.Int => "int",
            UhtEnumUnderlyingType.Int32 => "int",
            UhtEnumUnderlyingType.Int64 => "long",
            UhtEnumUnderlyingType.Uint16 => "ushort",
            UhtEnumUnderlyingType.Uint32 => "uint",
            UhtEnumUnderlyingType.Uint64 => "ulong",
            _ => throw new ArgumentOutOfRangeException(nameof(underlyingType), underlyingType, null)
        };
    }
}