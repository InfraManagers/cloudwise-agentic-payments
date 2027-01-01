import { useEffect, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useWorkspace } from '../store/workspace';
import { Logo } from './ui';

const icon = (path: ReactNode) => (
  <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" className="icon">
    {path}
  </svg>
);

const LINKS = [
  {
    to: '/',
    label: 'Recomendações',
    icon: icon(<path d="M3 17V9m5 8V3m5 14v-6m4 6V6" />),
  },
  {
    to: '/adicionar',
    label: 'Adicionar servidor',
    icon: icon(<path d="M3 4h14v5H3zM3 11h6M3 16h6M14 11.5v6M11 14.5h6" />),
  },
  {
    to: '/historico',
    label: 'Histórico',
    icon: icon(
      <>
        <circle cx="10" cy="10" r="7" />
        <path d="M10 6v4.3l2.8 1.7" />
      </>,
    ),
  },
  {
    to: '/resultados',
    label: 'Resultados',
    icon: icon(<path d="M3 5l5 5 3-3 6 7M17 9.5V14h-4.5" />),
  },
  {
    to: '/regras',
    label: 'Regras de compra',
    icon: icon(<path d="M10 2.5l6 2.2v4.6c0 4-2.6 6.8-6 8.2-3.4-1.4-6-4.2-6-8.2V4.7z" />),
  },
];

export function SourceBanner({ simulated }: { simulated: boolean }) {
  return (
    <p className="banner">
      {simulated
        ? 'Demonstração simulada neste navegador. Dados fictícios, sem pagamento e sem mudança em servidores.'
        : 'Dados de infraestrutura fictícios e pagamento em rede de teste. Nenhum servidor é alterado.'}
    </p>
  );
}

export function Shell() {
  const { company, signOut, api } = useWorkspace();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <div className="shell">
      <a className="skip" href="#conteudo">
        Ir para o conteúdo
      </a>
      <aside className="sidebar">
        <Logo />
        <nav aria-label="Principal">
          {LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.to === '/'}>
              {link.icon}
              {link.label}
            </NavLink>
          ))}
        </nav>
        <div className="account">
          <span title={company.name}>{company.name}</span>
          <button type="button" onClick={signOut}>
            Sair
          </button>
        </div>
      </aside>
      <div className="content">
        <SourceBanner simulated={api.simulation !== undefined} />
        <main id="conteudo" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
