// Exports Lackey, HighQuality and PDF card images from PSDs.
//
// In the background: python3 runPhotoshop.py export <folder>
//   Exports every PSD in the folder and prints any problems in the terminal.
//
// From Photoshop: File > Scripts > Browse... (or put it in Photoshop's
// Presets/Scripts folder, next to cardImageLib.jsx, to get a menu entry).
// - If any documents are open, every open document is exported as it is now,
//   unsaved changes included. They stay open and unchanged: the script works
//   on duplicates, so save your PSD yourself.
// - If nothing is open, it asks for a folder and exports every PSD in it.
// A popup lists problems at the end; a clean run finishes silently.
//
// Units and non-units can be mixed: portrait or landscape is read from each
// document's own size. Sizes, quality, the layers hidden for the PDF image
// and its rotation are set in cardImageLib.jsx.

#target photoshop
#include "cardImageLib.jsx"

function exportFolder(folder, log) {
    var files = psdFiles(folder);
    if (files.length === 0) log.push("No PSDs in " + folder.fsName);
    for (var k = 0; k < files.length; k++) {
        var doc = null;
        try {
            doc = app.open(files[k]);
            exportDoc(doc, log);
        } catch (e) {
            log.push(files[k].name + ": ERROR: " + e.message);
        } finally {
            if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        }
    }
    return files.length;
}

function main(args) {
    var log = [];
    if (startedByRunner(args)) {
        var count = withQuietSettings(function () { return exportFolder(new Folder(args[0]), log); });
        return "Exported " + count + " PSD(s) to " + OUTPUT_FOLDER.fsName + (log.length ? "\n" + log.join("\n") : "");
    }
    withQuietSettings(function () {
        if (app.documents.length > 0) {
            var docs = [];
            for (var i = 0; i < app.documents.length; i++) docs.push(app.documents[i]);
            for (var j = 0; j < docs.length; j++) {
                try { exportDoc(docs[j], log); }
                catch (e) { log.push(docs[j].name + ": ERROR: " + e.message); }
            }
        } else {
            var folder = Folder.selectDialog("Choose a folder of PSDs to export");
            if (folder) exportFolder(folder, log);
        }
    });
    if (log.length > 0) alert(log.length + " problem(s):\n\n" + log.join("\n"));
    return "";
}

main(typeof arguments !== "undefined" ? arguments : undefined);
