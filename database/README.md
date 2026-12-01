# Solution Graphs

Graphs are organized by textbook chapter so the project stays easy to browse and maintain.

```text
database/
  README.md
  dataset/
    ... (source NCERT PDFs & validation reference JSONs)
  class8_NCERT/
    chapter-7/
      ratio-proportion/
        g08-hegp107-ex001/
          graph.json
          graph.svg
        ...
  class10_NCERT/
    ...
```

Folder names identify the question; `graph_meta.problem_uuid` is its stable ID. Keep IDs unique, especially when one textbook example has multiple questions. The lemonade question retains `g08-hegp107-ex002`; the 6:8 ratio question uses `g08-hegp107-ex002-ratio`.

The `.json` file is the portable graph data, `.js` makes a graph available to the browser, and `.svg` is its visual representation. When adding or changing a graph, keep the same content and metadata in all three files. Update any app or test paths that load a graph after moving it.
