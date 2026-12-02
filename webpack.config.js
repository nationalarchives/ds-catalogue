const path = require("path");

module.exports = {
  entry: {
    main: "./src/scripts/main.js",
    analytics: "./src/scripts/analytics.js",
    "record-details": "./src/scripts/record-details.js",
    "catalogue-results": "./src/scripts/catalogue-results.js",
    "catalogue-landing": "./src/scripts/catalogue-landing.js",
    "chip-field": "./src/scripts/chip-field.js",
    "advanced-search-query": "./src/scripts/advanced-search-query.js",
    "image-viewer": "./src/scripts/image-viewer.js",
  },
  mode: "production",
  module: {
    rules: [
      {
        test: /\.js$/,
        exclude: /(node_modules|bower_components)/,
        use: {
          loader: "babel-loader",
          options: {
            presets: ["@babel/preset-env"],
          },
        },
      },
      {
        // Universal Viewer is pre-bundled by esbuild, leaving a dynamic
        // require() shim and one import() of a runtime URL that Webpack
        // cannot resolve and the browser never reaches. Scoped to the
        // package so the same patterns in other code still warns.
        test: /\.js$/,
        include: /node_modules[\\/]universalviewer[\\/]/,
        parser: {
          exprContextCritical: false,
          unknownContextCritical: false,
        },
      },
    ],
  },
  output: {
    path: path.resolve(__dirname, "app/static"),
    filename: "[name].min.js",
    // Universal Viewer's own dynamic imports
    chunkFilename: "uv/[id].[contenthash:8].js",
    // Clean up UV chunks with different hashes and would otherwise remain stale.
    clean: {
      keep: (asset) => !/^uv[\\/]/.test(asset),
    },
  },
  performance: {
    // Universal Viewer's chunks are several times the 244 KiB hint
    // Exclude them so the hint stays meaningful to the rest of the app.
    assetFilter: (asset) => !asset.startsWith("uv/"),
  },
  devtool: "source-map",
};
