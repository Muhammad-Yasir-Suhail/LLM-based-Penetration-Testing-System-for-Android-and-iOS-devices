# Baseline audit

The downloaded ZIP identifies upstream commit 67416828f6e58c6c122471327766b7535df4491b. It had no Git metadata. Restoring history and populating the index without checking out files revealed only the untracked local virtual environment. The work branch is feature/static-ast-engine.

| Area | Evidence at baseline | Engineering gap |
|---|---|---|
| Intake | apkValidator.ts, streamingApk.ts, storageManager.ts and upload/run routes validate, hash and retain local or blob input | External decoders require stricter entry-level bounds, local isolation and a real DEX |
| Analysis | axmlParser.ts and manifestAnalyzer.ts read binary XML. dexAnalyzer.ts reads string IDs. toolRegistry.ts and agentController.ts coordinate lightweight actions | No reconstructed Java, syntax tree or Smali stage |
| Interface | agent.ts models sessions and findings. Static analysis page imports mockCodeSnippets and displays fixed counts | Versioned offline review report and a real, distinct local viewer |
| Persistence | sessionStore.ts writes session JSON. Vercel upload path supports remote blob storage | Keep private local artifacts outside public and independent of session/agent state |
| Evaluation | CI runs fixtures, test:security and build. Generated fixtures contain test strings | Real compiled APK, independent annotations and parser-specific coverage |

The allocation assigns APK, decoded XML, Java AST and JSON export to Member 01. The overview includes IPA and a full autonomous pipeline. The PDF groups static and device work under a shared milestone. The detailed semester allocation takes precedence. The allocation's "granted" wording exceeds what a Manifest proves. The API reports requested and defined permissions. The overview's "Java bytecode" at the parser boundary means reconstructed Java text here. Stage-level research targets and chatbot metrics in the specifications are proposals, not Member 01 results. The separate formal reconnaissance study belongs to Member 02.

Initial production build lacked the Next executable. CI's named test command requires installed dependencies and generated fixtures. See TESTING_AND_EVALUATION.md for subsequent runs.
