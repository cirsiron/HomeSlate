import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

export function AlbumImportButton({
  children,
  folder = false,
  onFiles,
}: {
  children: ReactNode;
  folder?: boolean;
  onFiles: (files: FileList) => void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!folder) return;
    const input = inputRef.current;
    if (!input) return;
    input.setAttribute("webkitdirectory", "");
    input.setAttribute("directory", "");
  }, [folder]);

  return (
    <label className="album-import-button">
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        multiple={!folder}
        onChange={(event) => {
          if (event.target.files?.length) onFiles(event.target.files);
          event.target.value = "";
        }}
      />
      {children}
    </label>
  );
}
