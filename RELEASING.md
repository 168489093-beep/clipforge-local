# Release checklist

1. Decide the release scope from real bugs, testing, or requested features.
2. Update the version in `clipforge.py`, the changelog, and any changed instructions.
3. Run `python3 -m unittest discover -s tests -v`. To include the desktop test on headless Linux, run with Xvfb. Check GitHub Actions on the exact commit.
4. For changes to desktop or rendering, test on at least one real operating system and input video you own or are authorized to use. State untested platforms in the notes.
5. Inspect the commit diff, ensure no personal media, credentials, local folders or restricted third-party assets were included.
6. Create the matching semantic-version tag (for example `v0.2.0`) and a GitHub Release with the changelog and known limitations. A prerelease is appropriate until platform tests are complete.
7. Verify the release's source archive contains the expected files and instructions.

Do not fabricate benchmark data, usage statistics, contributors, feedback or maintenance history.
