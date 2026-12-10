import Form from 'react-bootstrap/Form';
import { useQuery } from '@tanstack/react-query';
import { groupsApi } from '../../Groups/api/groupsApi';

interface Props {
  value: 'all' | string[];
  onChange: (value: 'all' | string[]) => void;
}

export function TargetPicker({ value, onChange }: Props) {
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const isAll = value === 'all';
  const selected = isAll ? [] : value;

  return (
    <Form.Group className="mb-3">
      <Form.Label>Audience</Form.Label>
      <Form.Check
        type="radio"
        name="target-mode"
        label="All growers"
        checked={isAll}
        onChange={() => onChange('all')}
      />
      <Form.Check
        type="radio"
        name="target-mode"
        label="Specific group(s)"
        checked={!isAll}
        onChange={() => onChange(selected.length ? selected : [groups?.[0]?.group_id ?? ''])}
      />
      {!isAll && (
        <div className="ms-4 mt-2">
          {groups?.map((g) => (
            <Form.Check
              key={g.group_id}
              type="checkbox"
              label={g.name}
              checked={selected.includes(g.group_id)}
              onChange={() =>
                onChange(selected.includes(g.group_id) ? selected.filter((id) => id !== g.group_id) : [...selected, g.group_id])
              }
            />
          ))}
        </div>
      )}
    </Form.Group>
  );
}
