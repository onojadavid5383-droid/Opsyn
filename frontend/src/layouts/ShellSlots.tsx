import { createContext, useContext } from 'react';

export const ShellSlotsContext = createContext<{
  manualTools: HTMLDivElement | null;
  designToolbar: HTMLDivElement | null;
}>({ manualTools: null, designToolbar: null });

export const useShellSlots = () => useContext(ShellSlotsContext);
