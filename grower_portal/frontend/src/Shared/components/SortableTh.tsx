interface Props<F extends string> {
  field: F;
  label: string;
  sortField: F;
  sortDir: 'asc' | 'desc';
  onSort: (field: F) => void;
}

export function SortableTh<F extends string>({ field, label, sortField, sortDir, onSort }: Props<F>) {
  const active = sortField === field;
  return (
    <th
      role="button"
      onClick={() => onSort(field)}
      style={{ cursor: 'pointer', userSelect: 'none', whiteSpace: 'nowrap' }}
    >
      {label}
      {active && <span className="ms-1">{sortDir === 'asc' ? '▲' : '▼'}</span>}
    </th>
  );
}
