// Prints the text visible on each card in a folder of PSDs, for writing imageFixes.txt.
// Run with: python3 runPhotoshop.py text <folder>
// Line breaks show as " / ". Non-ASCII characters are printed by runPhotoshop.py as \uXXXX.

#target photoshop
#include "cardImageLib.jsx"

function dumpFolder(folder) {
    var out = [], files = psdFiles(folder);
    for (var k = 0; k < files.length; k++) {
        var doc = null;
        try {
            doc = app.open(files[k]);
            out.push("== " + baseName(File.decode(files[k].name)));
            var layers = visibleTextLayers(doc);
            for (var i = 0; i < layers.length; i++) {
                out.push("  " + layers[i].name + ": " + layers[i].textItem.contents.replace(/\r/g, " / "));
            }
        } catch (e) {
            out.push(files[k].name + ": ERROR: " + e.message);
        } finally {
            if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        }
    }
    return out.join("\n");
}

var args = typeof arguments !== "undefined" ? arguments : undefined;
startedByRunner(args) ? withQuietSettings(function () { return dumpFolder(new Folder(args[0])); }) : "Run this with runPhotoshop.py text <folder>";
