import type { ReactNode } from 'react';
import Container from 'react-bootstrap/Container';

export function AccountLayout({ children }: { children: ReactNode }) {
  return (
    <div className="d-flex align-items-center justify-content-center" style={{ minHeight: '100vh', background: '#f4f6f8' }}>
      <Container style={{ maxWidth: 420 }}>
        <h3 className="text-center mb-4">Dole Grower Portal</h3>
        <div className="bg-white p-4 rounded shadow-sm">{children}</div>
      </Container>
    </div>
  );
}
