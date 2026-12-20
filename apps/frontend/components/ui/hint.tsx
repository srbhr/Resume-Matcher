'use client';

import * as React from 'react';
import type { SwissTooltip } from './tooltip';

interface HintChildProps {
  'aria-label'?: string;
  disabled?: boolean;
  title?: string;
  ref?: React.Ref<HTMLElement>;
}

export interface HintProps {
  /** The hint's text. When it equals the control's aria-label, it names the control. */
  label: string;
  /** The control. While it's disabled, the hint is off. */
  children: React.ReactElement<HintChildProps>;
}

type Loaded = typeof SwissTooltip;
let loadedTooltip: Loaded | null = null;
let loadingTooltip: Promise<Loaded | null> | null = null;

function loadTooltip(): Promise<Loaded | null> {
  loadingTooltip ??= import('./tooltip')
    .then((module) => (loadedTooltip = module.SwissTooltip))
    .catch((error: unknown) => {
      console.warn('Tooltip failed to load; keeping the native title.', error);
      return null;
    });
  return loadingTooltip;
}

function setRef(ref: React.Ref<HTMLElement> | undefined, node: HTMLElement | null) {
  if (typeof ref === 'function') ref(node);
  else if (ref) ref.current = node;
}

/**
 * A short hint on a control. It paints as the native title, then becomes ui-sdk's
 * Tooltip (tooltip.tsx) once that code has loaded after paint, which keeps ui-sdk's
 * runtime out of every page's first load. The swap redraws the control, so it waits
 * while focus is inside it; if the code never arrives, the title stays.
 */
export function Hint({ label, children }: HintProps) {
  const [Loaded, setLoaded] = React.useState<Loaded | null>(() => loadedTooltip);
  const nodeRef = React.useRef<HTMLElement | null>(null);
  const childRef = children.props.ref;
  const ref = React.useCallback(
    (node: HTMLElement | null) => {
      nodeRef.current = node;
      setRef(childRef, node);
    },
    [childRef]
  );

  React.useEffect(() => {
    if (Loaded) return;
    let cancelled = false;
    const swap = (component: Loaded) => {
      if (!cancelled) setLoaded(() => component);
    };
    void loadTooltip().then((component) => {
      if (!component || cancelled) return;
      const node = nodeRef.current;
      if (node && node.contains(document.activeElement)) {
        node.addEventListener('focusout', () => swap(component), { once: true });
      } else {
        swap(component);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [Loaded]);

  if (Loaded) return <Loaded label={label}>{children}</Loaded>;
  return React.cloneElement(children, { title: children.props.disabled ? undefined : label, ref });
}
