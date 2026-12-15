import { useState } from 'react';

export function useSort<F extends string>(initialField: F, initialDir: 'asc' | 'desc' = 'asc') {
  const [sortField, setSortField] = useState<F>(initialField);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(initialDir);

  const toggleSort = (field: F) => {
    if (sortField === field) {
      setSortDir((dir) => (dir === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir('asc');
    }
  };

  return { sortField, sortDir, toggleSort };
}
