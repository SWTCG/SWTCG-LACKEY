// Shared code for exportCardImages.jsx and fixCardImages.jsx. Not run on its own.
//
// Exported images go to CardExports/Lackey and CardExports/PDF next to these
// scripts, named after the PSD. Existing files with the same name are replaced.

var LACKEY_SIZE = [312, 437];       // portrait width, height; swapped for landscape
var PDF_SIZE = [1500, 2100];
var LACKEY_QUALITY = 11;            // JPEG quality, 0-12
var PDF_QUALITY = 11;
var PDF_HIDDEN_LAYERS = ["Luminosity", "Color", "IDC Luminocity", "IDC Color"];
var OUTPUT_FOLDER = new Folder(File($.fileName).parent + "/CardExports");

function baseName(name) {
    return name.replace(/\.[^.]+$/, "");
}

function isHiddenForPdf(layerName) {
    for (var i = 0; i < PDF_HIDDEN_LAYERS.length; i++) {
        if (layerName === PDF_HIDDEN_LAYERS[i]) return true;
    }
    return false;
}

// Saves a resized, flattened copy of doc. Returns the names of the layers it hid.
function saveCopy(doc, name, size, subfolder, quality, landscape, hideLayers) {
    app.activeDocument = doc;
    var copy = doc.duplicate(name + " (export)", false);
    var hidden = [];
    try {
        if (hideLayers) {
            for (var i = 0; i < copy.layers.length; i++) {
                var layer = copy.layers[i];
                if (isHiddenForPdf(layer.name)) {
                    layer.visible = false;
                    hidden.push(layer.name);
                }
            }
        }
        try { copy.flatten(); } catch (e) { /* already flat */ }
        if (copy.mode !== DocumentMode.RGB) copy.changeMode(ChangeMode.RGB);
        if (copy.bitsPerChannel !== BitsPerChannelType.EIGHT) copy.bitsPerChannel = BitsPerChannelType.EIGHT;

        var w = landscape ? size[1] : size[0];
        var h = landscape ? size[0] : size[1];
        // Keeps the PSD's own dpi tag (600 on recent cards); only the pixel size changes.
        copy.resizeImage(new UnitValue(w, "px"), new UnitValue(h, "px"), copy.resolution, ResampleMethod.BICUBIC);

        var dir = new Folder(OUTPUT_FOLDER + "/" + subfolder);
        if (!dir.exists) dir.create();
        var opts = new JPEGSaveOptions();
        opts.quality = quality;
        opts.embedColorProfile = true;
        opts.formatOptions = FormatOptions.STANDARDBASELINE;
        opts.matte = MatteType.NONE;
        copy.saveAs(new File(dir + "/" + name + ".jpg"), opts, true, Extension.LOWERCASE);
    } finally {
        copy.close(SaveOptions.DONOTSAVECHANGES);
    }
    return hidden;
}

// Writes the Lackey and PDF images for doc. Problems are added to log.
function exportDoc(doc, log) {
    var name = baseName(doc.name);
    var landscape = doc.width.as("px") > doc.height.as("px");
    saveCopy(doc, name, LACKEY_SIZE, "Lackey", LACKEY_QUALITY, landscape, false);
    var hidden = saveCopy(doc, name, PDF_SIZE, "PDF", PDF_QUALITY, landscape, true);
    if (hidden.length !== 2) {
        log.push(name + ": WARNING: hid " + hidden.length + " layers for the PDF image (" + hidden.join(", ") + "), expected 2");
    }
}

function psdFiles(folder) {
    var files = folder.getFiles(function (f) { return f instanceof File && /\.psd$/i.test(f.name); });
    files.sort(function (a, b) { return a.name < b.name ? -1 : a.name > b.name ? 1 : 0; });
    return files;
}

// Text layers that are visible on the card: the layer and every group above it are visible.
function visibleTextLayers(container, out) {
    out = out || [];
    for (var i = 0; i < container.layers.length; i++) {
        var layer = container.layers[i];
        if (!layer.visible) continue;
        if (layer.typename === "LayerSet") visibleTextLayers(layer, out);
        else if (layer.kind === LayerKind.TEXT) out.push(layer);
    }
    return out;
}

// Runs fn with pixel units and no dialogs, restoring the user's settings afterwards.
function withQuietSettings(fn) {
    var oldUnits = app.preferences.rulerUnits;
    var oldDialogs = app.displayDialogs;
    app.preferences.rulerUnits = Units.PIXELS;
    app.displayDialogs = DialogModes.NO;
    try { return fn(); }
    finally {
        app.preferences.rulerUnits = oldUnits;
        app.displayDialogs = oldDialogs;
    }
}

// True when the script was started by runPhotoshop.py, which passes the folder as an argument.
function startedByRunner(args) {
    return typeof args !== "undefined" && args.length > 0;
}
