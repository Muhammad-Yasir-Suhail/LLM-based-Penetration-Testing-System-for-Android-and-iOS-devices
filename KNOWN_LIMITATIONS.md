# Known limitations

- Live Android emulator and proxy verification did not run on this machine. Dynamic Recon's recorded results are separate from the static-analysis job and model review.
- Ollama imports and uses the supplied weights. The exact relationship between these weights and the training notebooks is unverified. Measured timings reflect this machine and these specific requests.
- Copilot ranks a shortlist of eight recorded static indicators. It does not generate new findings or execute model actions. The input format is Android APK. No new iOS, PTG execution or FYP-2 capabilities were verified.
- Static reports can be partial because of decompiler failures and bounded extraction. Copilot reads reports up to 100 MiB locally and sends only compact indicator metadata to the model.
- The upstream repository already tracks `member3/apks/AndroGoat.apk`. The integration adds no APK binaries, credentials, reports or weights to Git.
