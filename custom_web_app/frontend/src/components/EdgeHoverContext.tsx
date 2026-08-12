import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from "react";

type EdgeHoverContextValue = {
  hoveredEdgeId: string | null;
  onEdgeHoverStart: (id: string) => void;
  onEdgeHoverEnd: (id: string) => void;
  pinEdgeHover: (id: string) => void;
  unpinEdgeHover: (id: string) => void;
};

const EdgeHoverContext = createContext<EdgeHoverContextValue | null>(null);

export function EdgeHoverProvider({ children }: { children: ReactNode }) {
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);
  const pinnedRef = useRef<string | null>(null);
  const leaveTimerRef = useRef<number | null>(null);

  const onEdgeHoverStart = useCallback((id: string) => {
    if (leaveTimerRef.current) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
    setHoveredEdgeId(id);
  }, []);

  const onEdgeHoverEnd = useCallback((id: string) => {
    if (pinnedRef.current === id) return;
    leaveTimerRef.current = window.setTimeout(() => {
      setHoveredEdgeId((current) => (current === id ? null : current));
    }, 180);
  }, []);

  const pinEdgeHover = useCallback((id: string) => {
    if (leaveTimerRef.current) {
      window.clearTimeout(leaveTimerRef.current);
      leaveTimerRef.current = null;
    }
    pinnedRef.current = id;
    setHoveredEdgeId(id);
  }, []);

  const unpinEdgeHover = useCallback((id: string) => {
    if (pinnedRef.current === id) {
      pinnedRef.current = null;
      setHoveredEdgeId(null);
    }
  }, []);

  return (
    <EdgeHoverContext.Provider
      value={{
        hoveredEdgeId,
        onEdgeHoverStart,
        onEdgeHoverEnd,
        pinEdgeHover,
        unpinEdgeHover,
      }}
    >
      {children}
    </EdgeHoverContext.Provider>
  );
}

export function useEdgeHover() {
  const context = useContext(EdgeHoverContext);
  if (!context) {
    throw new Error("useEdgeHover must be used within EdgeHoverProvider");
  }
  return context;
}
