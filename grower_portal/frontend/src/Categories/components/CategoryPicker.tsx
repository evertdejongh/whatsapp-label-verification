import Form from 'react-bootstrap/Form';
import { useQuery } from '@tanstack/react-query';
import { categoriesApi } from '../api/categoriesApi';
import { UNCATEGORIZED } from '../../Documents/api/documentsApi';

interface Props {
  value: string;
  onChange: (value: string) => void;
}

export function CategoryPicker({ value, onChange }: Props) {
  const { data: categories } = useQuery({ queryKey: ['categories'], queryFn: categoriesApi.list });

  return (
    <Form.Group className="mb-3">
      <Form.Label>Category</Form.Label>
      <Form.Select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{UNCATEGORIZED}</option>
        {categories?.map((c) => (
          <option key={c.category_id} value={c.name}>{c.name}</option>
        ))}
      </Form.Select>
    </Form.Group>
  );
}
