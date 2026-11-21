import { createContext, useContext } from 'react';

export const ShellSlotsContext = createContext<{
  manualTools: HTMLDivElement | null;
  designToolbar: HTMLDivElement | null;
  /** In the top bar beside the breadcrumb: the open design's name, version and status */
  designTitle: HTMLDivElement | null;
}>({ manualTools: null, designToolbar: null, designTitle: null });

export const useShellSlots = () => useContext(ShellSlotsContext);
