import { useLocation } from "react-router-dom";
import { EmptyState, PageContainer, RunsIcon } from "../shared/ui";
import { ActionButton } from "../shared/ui";
import { useNavigate } from "react-router-dom";
import { useT } from "../shared/i18n";

/**
 * Rota inexistente.
 *
 * Existe porque a aplicação passou a ter URLs coláveis, e URL colável é URL
 * que chega errada: um `/runs/` truncado no chat, um identificador de run que
 * foi apagado do disco. Sem esta tela o `<Outlet />` renderizava vazio e o
 * sintoma era uma página em branco.
 */
export function NotFound() {
  const { pathname } = useLocation();
  const navegar = useNavigate();
  const t = useT();

  return (
    <PageContainer maxWidth="narrow">
      <EmptyState
        icon={<RunsIcon size={24} strokeWidth={1.75} />}
        title={t.naoEncontrado.titulo}
        description={
          <>
            Nothing answers at{" "}
            <code className="font-mono text-secondary">{pathname}</code>.
          </>
        }
      >
        <ActionButton onClick={() => navegar("/runs")}>
          {t.naoEncontrado.acao}
        </ActionButton>
      </EmptyState>
    </PageContainer>
  );
}

export default NotFound;
