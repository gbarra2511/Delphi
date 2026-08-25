import { useLocation } from "react-router-dom";
import { DataCard, EmptyState, PageContainer, RunsIcon } from "../shared/ui";
import { ActionButton } from "../shared/ui";
import { useNavigate } from "react-router-dom";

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

  return (
    <PageContainer maxWidth="narrow">
      <DataCard padding="none">
        <EmptyState
          icon={<RunsIcon size={24} strokeWidth={1.75} />}
          title="Esta página não existe"
          description={
            <>
              Nada responde por{" "}
              <code className="font-mono text-secondary">{pathname}</code>.
            </>
          }
        >
          <ActionButton onClick={() => navegar("/runs")}>
            Ir para os runs
          </ActionButton>
        </EmptyState>
      </DataCard>
    </PageContainer>
  );
}

export default NotFound;
