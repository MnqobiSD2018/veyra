import { useEffect } from 'react';

export function useTitle(title?: string) {
  useEffect(() => {
    document.title = title ? `${title} | VEYRA` : 'VEYRA | Fashion, redefined';
  }, [title]);
}
