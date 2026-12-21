// Applies text fixes from imageFixes.txt to card PSDs, saves the PSDs over the
// originals and exports their Lackey, HighQuality and PDF images (see exportCardImages.jsx).
//
// In the background: python3 runPhotoshop.py fix <folder> [--fixes <file>]
// From Photoshop: File > Scripts > Browse... asks for the folder and reads
// imageFixes.txt next to this script.
//
// imageFixes.txt is UTF-8, one fix per line, tab-separated:
//   PSD name (no .psd)  <tab>  find  <tab>  replace  [<tab>  count]
// Blank lines and lines starting with # are ignored. count is how many times
// the find text appears on the card (default 1); any other number is an error.
//
// Matching only looks at text that is visible on the card and ignores case. In
// the find text, a straight or curly quote matches any quote of the same kind.
// The replacement is typed as written, so write curly quotes and apostrophes
// there (“ ” ’), as the cards use them, except in typelines: their font has no
// curly apostrophe and leaves a gap, so use ' there. In a typeline, if the matched text is all
// lowercase or all caps, the replacement is changed to match. Text that
// runs across a line break can't be replaced by the script: it reports an ERROR.
//
// A PSD is saved and exported only if every fix for it applies. Otherwise it
// is closed unchanged and reported as an ERROR. FLAG marks a saved PSD worth
// a look: a changed text layer got wider or taller (a line grew or wrapped), a
// changed line is now short enough for the next line's first word to fit, or the
// card's visible text contains a straight quote or apostrophe.

#target photoshop
#include "cardImageLib.jsx"

var SIZE_TOLERANCE = 1; // px

function readFixes(file) {
    var fixes = {}, problems = [];
    file.encoding = "UTF-8";
    if (!file.open("r")) throw new Error("Can't open " + file.fsName);
    var lineNo = 0;
    while (!file.eof) {
        var line = file.readln();
        lineNo++;
        if (lineNo === 1) line = line.replace(/^﻿/, "");
        if (/^\s*(#|$)/.test(line)) continue;
        var cols = line.split("\t");
        if (cols.length < 3 || cols[0] === "" || cols[1] === "") {
            problems.push("imageFixes line " + lineNo + ": expected PSD name, find, replace");
            continue;
        }
        var key = cols[0].toLowerCase();
        if (!fixes[key]) fixes[key] = [];
        fixes[key].push({ find: cols[1], replace: cols[2], count: cols[3] ? parseInt(cols[3], 10) : 1, line: lineNo });
    }
    file.close();
    return { fixes: fixes, problems: problems };
}

// Regex for text written in plain ASCII, tolerant of quote style and line breaks.
function looseRegex(text) {
    var out = "";
    for (var i = 0; i < text.length; i++) {
        var c = text.charAt(i);
        if (c === "'" || c === "‘" || c === "’") out += "['‘’]";
        else if (c === '"' || c === "“" || c === "”") out += "[\"“”]";
        else if (c === " ") out += "[ \\r]+";
        else out += c.replace(/[\\^$.*+?()[\]{}|\/-]/g, "\\$&");
    }
    return new RegExp(out, "gi");
}

// Typelines are stored in lowercase on some PSDs (the font shows them as capitals),
// so a typeline match that is all lowercase or all caps gets the replacement in that case too.
// Other text keeps the replacement as written ("unit pilot." -> "unit Pilot.").
function isTypeline(layer) {
    return /type ?line/i.test(layer.name);
}

function matchCase(layer, matched, replace) {
    if (!isTypeline(layer)) return replace;
    var letters = matched.replace(/[^A-Za-z]/g, "");
    if (letters && letters === letters.toLowerCase()) return replace.toLowerCase();
    if (letters.length > 1 && letters === letters.toUpperCase()) return replace.toUpperCase();
    return replace;
}

function findMatches(layers, regex) {
    var found = [];
    for (var i = 0; i < layers.length; i++) {
        var text = layers[i].textItem.contents, m;
        regex.lastIndex = 0;
        while ((m = regex.exec(text)) !== null) found.push({ layer: layers[i], text: m[0] });
    }
    return found;
}

// Edit > Find and Replace Text on the selected text layer only. Keeps each character's formatting.
// "Search All Layers" stays off: searching a layer makes Photoshop re-lay out its text with this
// machine's fonts, which shifts the spacing of layers the fix doesn't touch.
function photoshopReplace(find, replace) {
    var d = new ActionDescriptor(), r = new ActionReference();
    r.putProperty(stringIDToTypeID("property"), stringIDToTypeID("findReplace"));
    r.putEnumerated(stringIDToTypeID("textLayer"), stringIDToTypeID("ordinal"), stringIDToTypeID("allEnum"));
    d.putReference(charIDToTypeID("null"), r);
    var u = new ActionDescriptor();
    u.putString(stringIDToTypeID("find"), find);
    u.putString(stringIDToTypeID("replace"), replace);
    u.putBoolean(stringIDToTypeID("checkAll"), false);
    u.putBoolean(stringIDToTypeID("forward"), true);
    u.putBoolean(stringIDToTypeID("caseSensitive"), true);
    u.putBoolean(stringIDToTypeID("wholeWord"), false);
    u.putBoolean(stringIDToTypeID("ignoreAccents"), false);
    d.putObject(stringIDToTypeID("using"), stringIDToTypeID("findReplace"), u);
    executeAction(stringIDToTypeID("replace"), d, DialogModes.NO);
}

function indexOfLayer(list, layer) {
    for (var i = 0; i < list.length; i++) if (list[i] === layer) return i;
    return -1;
}

function layerSize(layer) {
    var b = layer.bounds;
    return { w: b[2].as("px") - b[0].as("px"), h: b[3].as("px") - b[1].as("px") };
}

function layerTexts(layers) {
    var parts = [];
    for (var i = 0; i < layers.length; i++) parts.push(layers[i].textItem.contents);
    return parts;
}

function show(text) {
    return text.replace(/\r/g, " / ");
}

// Applies the fixes to doc. Returns { errors: [...], flags: [...], edits: [{layer, before}] },
// with each changed layer and its old text in edits.
function applyFixes(doc, fixes) {
    var errors = [], flags = [], edits = [];
    var sizesBefore = [];  // [{layer, size}] for every layer a fix touches

    // Check every fix before changing anything.
    var layers = visibleTextLayers(doc);
    var plans = [];
    for (var i = 0; i < fixes.length; i++) {
        var fix = fixes[i];
        var matches = findMatches(layers, looseRegex(fix.find));
        if (matches.length !== fix.count) {
            errors.push("\"" + fix.find + "\" found " + matches.length + " time(s), expected " + fix.count + " (line " + fix.line + ")");
            continue;
        }
        var exact = {};
        for (var j = 0; j < matches.length; j++) {
            if (matches[j].text.indexOf("\r") !== -1) {
                errors.push("\"" + fix.find + "\" spans a line break in " + matches[j].layer.name + "; fix it by hand (line " + fix.line + ")");
            }
            if (!exact[matches[j].text]) exact[matches[j].text] = [];
            if (indexOfLayer(exact[matches[j].text], matches[j].layer) === -1) exact[matches[j].text].push(matches[j].layer);
            sizesBefore.push({ layer: matches[j].layer, size: layerSize(matches[j].layer), text: matches[j].layer.textItem.contents });
        }
        plans.push({ fix: fix, exact: exact });
    }
    if (errors.length) return { errors: errors, flags: flags };

    // After each replace, the card's visible text must be exactly the old text with that one substitution.
    for (var p = 0; p < plans.length; p++) {
        var plan = plans[p];
        var expected = layerTexts(layers);
        for (var text in plan.exact) {
            // Select each layer the text is on: the search covers only the selected layer,
            // and Find and Replace is unavailable while an image layer is selected.
            for (var li = 0; li < plan.exact[text].length; li++) {
                var target = plan.exact[text][li], at = indexOfLayer(layers, target);
                var replacement = matchCase(target, text, plan.fix.replace);
                expected[at] = expected[at].split(text).join(replacement);
                doc.activeLayer = target;
                photoshopReplace(text, replacement);
            }
        }
        if (layerTexts(visibleTextLayers(doc)).join("\n") !== expected.join("\n")) {
            errors.push("\"" + plan.fix.find + "\" -> \"" + plan.fix.replace + "\" didn't change the text as expected (line " + plan.fix.line + ")");
        }
    }
    if (errors.length) return { errors: errors, flags: flags };

    var seen = {};
    for (var s = 0; s < sizesBefore.length; s++) {
        var layer = sizesBefore[s].layer;
        if (seen[layer.name]) continue;
        seen[layer.name] = true;
        edits.push({ layer: layer, before: sizesBefore[s].text, width: sizesBefore[s].size.w });
        var a = sizesBefore[s].size, b = layerSize(layer);
        if (b.w > a.w + SIZE_TOLERANCE) flags.push(layer.name + " got " + Math.round(b.w - a.w) + "px wider");
        if (Math.abs(b.h - a.h) > SIZE_TOLERANCE) flags.push(layer.name + " height changed by " + Math.round(b.h - a.h) + "px");
    }
    var visible = visibleTextLayers(doc);
    for (var v = 0; v < visible.length; v++) {
        // The typeline font has no curly apostrophe, so a straight one is correct there.
        var t = visible[v].textItem.contents, m, straight = isTypeline(visible[v]) ? /.{0,15}".{0,15}/g : /.{0,15}['"].{0,15}/g;
        while ((m = straight.exec(t)) !== null) flags.push("straight quote in " + visible[v].name + ": ..." + show(m[0]) + "...");
    }
    return { errors: errors, flags: flags, edits: edits };
}

function fixFolder(folder, fixesFile) {
    var report = [], read = readFixes(fixesFile);
    report = report.concat(read.problems);
    var files = psdFiles(folder), fixed = 0, skipped = [];
    for (var k = 0; k < files.length; k++) {
        var name = baseName(File.decode(files[k].name));
        var fixes = read.fixes[name.toLowerCase()];
        if (!fixes) { skipped.push(files[k].name); continue; }
        var doc = null;
        try {
            doc = app.open(files[k]);
            var result = applyFixes(doc, fixes);
            if (result.errors.length) {
                report.push(name + ": ERROR, not saved:\n    " + result.errors.join("\n    "));
                continue;
            }
            doc.save();
            var exportLog = [];
            exportDoc(doc, exportLog);
            fixed++;
            var notes = result.flags.concat(exportLog);
            // Done last, because measuring changes the open document (it's closed without saving).
            for (var ed = 0; ed < result.edits.length; ed++) {
                var edit = result.edits[ed], gaps = shortenedLines(edit.layer, edit.before, edit.layer.textItem.contents, edit.width);
                for (var g = 0; g < gaps.length; g++) {
                    notes.push(edit.layer.name + " has a short line: \"" + gaps[g].word + "\" now fits after \"..." + gaps[g].line.slice(-40) + "\"");
                }
            }
            report.push(name + (notes.length ? ": FLAG:\n    " + notes.join("\n    ") : ": OK"));
        } catch (e) {
            report.push(name + ": ERROR: " + e.message + (e.line ? " (script line " + e.line + ")" : ""));
        } finally {
            if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        }
    }
    if (skipped.length) report.push("No fixes listed for: " + skipped.join(", "));
    return "Fixed and exported " + fixed + " PSD(s)\n" + report.join("\n");
}

function main(args) {
    if (startedByRunner(args)) {
        return withQuietSettings(function () { return fixFolder(new Folder(args[0]), new File(args[1])); });
    }
    var folder = Folder.selectDialog("Choose a folder of PSDs to fix");
    if (!folder) return "";
    var report = withQuietSettings(function () {
        return fixFolder(folder, new File(File($.fileName).parent + "/imageFixes.txt"));
    });
    alert(report);
    return "";
}

main(typeof arguments !== "undefined" ? arguments : undefined);
