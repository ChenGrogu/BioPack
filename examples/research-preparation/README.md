# Local method retrieval and preparation

No model credential is needed for these commands:

```bash
biopack knowledge index --root ./knowledge
biopack knowledge search --root ./knowledge --domain bulk_rna --query "differential expression raw counts"
```

Start the installed web console with a private, separate state directory:

```bash
biopack web --port 8800 --state-dir ./state --connection-file ./connection.json --open
```

1. **Package a method** already accepts free text plus PDF/repositories. A method
   selected in **Local method index** becomes a reference, not a submitted build.
2. In **My data**, upload h5ad/CSV/TSV, select the real layer/orientation and supply
   source-backed metadata. Inspect conversion results and method prerequisites.
3. Select an installed workflow and validate its request, then choose **Use for
   benchmark preparation**. Select another delivery using the exact same interface.
   Alternatively upload an existing unchanged request and its input files.
4. Download the preparation ZIP. Its README contains the standalone command; its
   `preparation.json` contains exact entry IDs and checksums. Obtain the full method
   bundles separately. They may reference a common image.

Data conversion does not normalize, predict modalities, invent labels/replicates or
change an algorithm. Preparation does not execute analyses. Use a new output directory
for each exported runner invocation, and keep all outcomes including failures.

Full release details: [dev10 guide](../../docs/release-0.8.5.dev10.md).
