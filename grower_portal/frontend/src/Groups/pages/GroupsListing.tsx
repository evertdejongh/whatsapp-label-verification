import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Table from 'react-bootstrap/Table';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { SortableTh } from '../../Shared/components/SortableTh';
import { useSort } from '../../Shared/hooks/useSort';
import { naturalCompare } from '../../Shared/utils/naturalCompare';
import { groupsApi } from '../api/groupsApi';

type SortField = 'name' | 'description';

export function GroupsListing() {
  const queryClient = useQueryClient();
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const { sortField, sortDir, toggleSort } = useSort<SortField>('name');

  const createMutation = useMutation({
    mutationFn: () => groupsApi.create({ name, description }),
    onSuccess: () => {
      setName('');
      setDescription('');
      queryClient.invalidateQueries({ queryKey: ['groups'] });
      toast.success('Group created');
    },
    onError: () => toast.error('Could not create group'),
  });

  const removeMutation = useMutation({
    mutationFn: (id: string) => groupsApi.remove(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['groups'] });
      toast.success('Group deleted');
    },
  });

  return (
    <div>
      <PageHeading title="Manage Groups" />

      <Form
        className="d-flex gap-2 mb-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) createMutation.mutate();
        }}
      >
        <Form.Control placeholder="Group name" value={name} onChange={(e) => setName(e.target.value)} />
        <Form.Control placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
        <Button type="submit" disabled={!name.trim() || createMutation.isPending}>Add group</Button>
      </Form>

      <Table responsive hover>
        <thead>
          <tr>
            <SortableTh field="name" label="Name" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <SortableTh field="description" label="Description" sortField={sortField} sortDir={sortDir} onSort={toggleSort} />
            <th></th>
          </tr>
        </thead>
        <tbody>
          {[...(groups ?? [])]
            .sort((a, b) => naturalCompare(a[sortField] ?? '', b[sortField] ?? '') * (sortDir === 'asc' ? 1 : -1))
            .map((g) => (
            <tr key={g.group_id}>
              <td>{g.name}</td>
              <td>{g.description}</td>
              <td>
                <Button size="sm" variant="outline-danger" onClick={() => removeMutation.mutate(g.group_id)}>
                  Delete
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
