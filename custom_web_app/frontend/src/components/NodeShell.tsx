import type { MouseEvent, ReactNode } from "react";

type NodeShellProps = {
  children: ReactNode;
  className?: string;
  onDelete?: () => void;
};

export function NodeShell({ children, className = "", onDelete }: NodeShellProps) {
  const handleDelete = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    onDelete?.();
  };

  return (
    <div className={`canvas-node-shell ${className}`.trim()}>
      {onDelete ? (
        <button
          type="button"
          className="canvas-node__delete"
          aria-label="Delete node"
          onClick={handleDelete}
        >
          ×
        </button>
      ) : null}
      {children}
    </div>
  );
}
