import { useQuery } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Table from 'react-bootstrap/Table';
import { PageHeading } from '../../Shared/components/PageHeading';
import { eventsApi } from '../api/eventsApi';

export function Calendar() {
  const { data: events, isLoading } = useQuery({ queryKey: ['events'], queryFn: eventsApi.list });
  const sorted = [...(events ?? [])].sort((a, b) => a.start.localeCompare(b.start));

  return (
    <div>
      <PageHeading title="Calendar" />
      {isLoading && <Spinner animation="border" size="sm" />}
      {!isLoading && sorted.length === 0 && <p className="text-muted">No upcoming events.</p>}
      {sorted.length > 0 && (
        <Table responsive hover>
          <thead>
            <tr>
              <th>When</th>
              <th>Title</th>
              <th>Location</th>
              <th>Description</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((event) => (
              <tr key={event.event_id}>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {new Date(event.start).toLocaleString()}
                  {event.end && <> &ndash; {new Date(event.end).toLocaleString()}</>}
                </td>
                <td>{event.title}</td>
                <td>{event.location}</td>
                <td>{event.description}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
