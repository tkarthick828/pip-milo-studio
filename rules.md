

---

## 12. Mandatory Automated Post-Render Release Gate (Zero-Prompt Enforcement)
1. **No Manual Follow-Up Required:** Whenever a full render runs (i.e., `--draft` is NOT passed), `auto_assemble_song.py` / `build_*.py` MUST automatically execute `finalize_release_package()` immediately after exporting the master `.mp4`—never wait for the user to ask for thumbnails, metadata, or Shorts.
2. **Auto-Generated Thumbnail (`0` Credits via Python Pillow):**
   - If `Projects/<ProjectName>/thumbnail_base.png` exists, use it; otherwise automatically extract the sharpest bright chorus frame from the rendered `.mp4`.
   - Resize to `1280x720`, overlay bold bubbly high-contrast **Song Title** text (with thick dark outline + drop shadow) and the `Brand_Assets/Pip_Milo_Watermark.png` badge in the top-right corner, and save to `Final_Videos/<Song_Title>_thumbnail.png`.
3. **Auto-Generated YouTube Metadata:**
   - Automatically write `Final_Videos/<Song_Title>_metadata.txt` containing the SEO Title, Description with clean sing-along lyrics (all `[...]` tags stripped), Tags, and `Audience: Yes, it's made for kids`.
4. **Auto-Generated `9:16` Vertical Short:**
   - Automatically slice and crop the designated 25–35s chorus window to `1080x1920` (`Final_Videos/<Song_Title>_short.mp4`).
5. **Exit Gate:** The build script MUST verify that all 4 release artifacts (`<Song_Title>.mp4`, `<Song_Title>_thumbnail.png`, `<Song_Title>_metadata.txt`, and `<Song_Title>_short.mp4`) exist and are non-empty before printing `BUILD COMPLETE`.
