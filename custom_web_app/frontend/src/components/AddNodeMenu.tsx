import { useRef, useState, type DragEvent, type KeyboardEvent, type MouseEvent } from "react";
import {
  DRAG_NODE_TYPE_KEY,
  PALETTE_NODES,
  type PaletteNodeType,
} from "./nodePalette";

type AddNodeMenuProps = {
  open: boolean;
  onClose: () => void;
  onAdd: (type: PaletteNodeType) => void;
};

function PaletteIcon({ type }: { type: PaletteNodeType }) {
  if (type === "start") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.5" />
        <path d="M9.5 12h5M12 9.5v5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
    );
  }

  if (type === "end") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.5" />
        <rect x="9" y="9" width="6" height="6" rx="1" fill="currentColor" />
      </svg>
    );
  }

  if (type === "agent") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <rect x="4" y="4" width="16" height="16" rx="4" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="12" cy="10" r="2.5" stroke="currentColor" strokeWidth="1.5" />
        <path d="M8.5 15.5c.9-1.4 2.2-2 3.5-2s2.6.6 3.5 2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
    );
  }

  if (type === "action") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <path
          d="M13 3 6 14h5l-1 7 8-12h-5l0-6Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (type === "while") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <path
          d="M4.5 12a7.5 7.5 0 0 1 12.4-5.7M19.5 12a7.5 7.5 0 0 1-12.4 5.7"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
        <path
          d="M16.2 4.8 17 8.2l-3.4-.8M7.8 19.2 7 15.8l3.4.8"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (type === "hitl") {
    return (
      <svg viewBox="0 0 24 24" fill="none">
        <path
          d="M12 3a5 5 0 0 1 5 5v1h1a3 3 0 0 1 0 6h-1v1a5 5 0 0 1-10 0v-1H6a3 3 0 0 1 0-6h1V8a5 5 0 0 1 5-5Z"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
        <path
          d="M9.5 12h5M12 9.5v5"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  return (
    <svg viewBox="0 0 24 24" fill="none">
      <path d="M12 3 21 12 12 21 3 12Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}

function beginDrag(event: DragEvent<HTMLDivElement>, nodeType: PaletteNodeType) {
  event.dataTransfer.setData(DRAG_NODE_TYPE_KEY, nodeType);
  event.dataTransfer.setData("text/plain", nodeType);
  event.dataTransfer.effectAllowed = "move";
}

export function AddNodeMenu({ open, onClose, onAdd }: AddNodeMenuProps) {
  const suppressClickRef = useRef(false);
  const [dragging, setDragging] = useState(false);

  if (!open) return null;

  const handleItemClick = (
    event: MouseEvent<HTMLDivElement>,
    type: PaletteNodeType,
  ) => {
    event.stopPropagation();
    if (suppressClickRef.current) return;
    onAdd(type);
    onClose();
  };

  return (
    <>
      <button
        type="button"
        className={
          dragging
            ? "add-menu__backdrop add-menu__backdrop--pass-through"
            : "add-menu__backdrop"
        }
        onClick={(event) => {
          event.stopPropagation();
          onClose();
        }}
        aria-label="Close add node menu"
      />
      <div
        className="add-menu add-menu--dropdown"
        role="menu"
        aria-label="Add node"
        onClick={(event) => event.stopPropagation()}
      >
        <p className="add-menu__hint">Drag onto canvas or click to add</p>
        {PALETTE_NODES.map((item) => (
          <div
            key={item.type}
            role="menuitem"
            tabIndex={0}
            className="add-menu__item add-menu__item--row add-menu__item--draggable"
            draggable
            onPointerDown={() => {
              suppressClickRef.current = false;
            }}
            onDragStart={(event) => {
              suppressClickRef.current = true;
              setDragging(true);
              beginDrag(event, item.type);
            }}
            onDragEnd={() => {
              setDragging(false);
              onClose();
              window.setTimeout(() => {
                suppressClickRef.current = false;
              }, 0);
            }}
            onClick={(event) => handleItemClick(event, item.type)}
            onKeyDown={(event: KeyboardEvent<HTMLDivElement>) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              onAdd(item.type);
              onClose();
            }}
          >
            <span className={`add-menu__icon ${item.iconClass}`} aria-hidden="true">
              <PaletteIcon type={item.type} />
            </span>
            <span>
              <strong>{item.label}</strong>
              <small>{item.description}</small>
            </span>
          </div>
        ))}
      </div>
    </>
  );
}
