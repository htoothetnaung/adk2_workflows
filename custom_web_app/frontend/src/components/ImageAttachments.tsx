import { useEffect, useState } from "react";
import "./ImageAttachments.css";

export type ImageAttachment = {name: string; mime_type: "image/png" | "image/jpeg"; data_base64: string};
const base = import.meta.env.VITE_API_BASE ?? "/api";

async function asAttachment(file: File): Promise<ImageAttachment> {
  if (!["image/png", "image/jpeg"].includes(file.type) || file.size > 4 * 1024 * 1024) throw new Error("Use PNG/JPEG images no larger than 4 MiB each.");
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read image"));
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.readAsDataURL(file);
  });
  return {name: file.name.slice(0, 160), mime_type: file.type as ImageAttachment["mime_type"], data_base64: data};
}

export function ImageAttachments({images, onChange, disabled = false, fixtures = false}: {
  images: ImageAttachment[]; onChange: (images: ImageAttachment[]) => void; disabled?: boolean; fixtures?: boolean;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [samples, setSamples] = useState<Array<{id: string; label: string}>>([]);
  useEffect(() => {
    if (fixtures) fetch(`${base}/image-workflows/fixtures`).then(response => {
      if (!response.ok) throw new Error("Could not load image fixtures");
      return response.json();
    }).then(data => setSamples(data.fixtures)).catch(e => setError(e.message));
  }, [fixtures]);
  async function add(files: File[]) {
    setError(""); setBusy(true);
    try {
      if (images.length + files.length > 2) throw new Error("Attach at most two images. Remove an existing image first.");
      onChange([...images, ...await Promise.all(files.map(asAttachment))]);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  async function sample(id: string) {
    setBusy(true); setError("");
    try {
      const response = await fetch(`${base}/image-workflows/fixtures/${encodeURIComponent(id)}`);
      if (!response.ok) throw new Error("Could not load fixture image");
      const file = new File([await response.blob()], "synthetic-image.png", {type: "image/png"});
      onChange([await asAttachment(file)]);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  return <section className="image-attachments" aria-label="Image attachments">
    <label>Attach PNG/JPEG · up to 2 images, 4 MiB each
      <input type="file" accept="image/png,image/jpeg" multiple disabled={disabled || busy} onChange={e => {void add(Array.from(e.target.files ?? [])); e.target.value = "";}}/>
    </label>
    {fixtures && <div className="image-attachments__samples">{samples.map(item => <button type="button" disabled={disabled || busy} key={item.id} onClick={() => void sample(item.id)}>{item.label}</button>)}</div>}
    <div className="image-attachments__previews">{images.map((image, index) => <figure key={`${image.name}-${index}`}>
      <img src={`data:${image.mime_type};base64,${image.data_base64}`} alt={`Attached image ${index + 1}: ${image.name}`}/>
      <figcaption>{image.name}</figcaption><button type="button" disabled={disabled || busy} onClick={() => onChange(images.filter((_, i) => i !== index))}>Remove image {index + 1}</button>
    </figure>)}</div>
    {error && <p role="alert" className="classifier-panel__error">{error}</p>}
    <p className="classifier-panel__hint">Images go to the selected classifier and, for a full image chain, the server-configured vision specialist shown in Test Agent. Use synthetic/non-sensitive data. Filenames and fixture labels are not sent as hidden model hints.</p>
  </section>;
}
