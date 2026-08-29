/**
 * Barril de ícones — Lucide é a biblioteca única do projeto.
 *
 * Nenhuma tela importa `lucide-react` direto: a troca de biblioteca e a
 * renomeação de um ícone ficam neste arquivo. Convenção `…Icon` sobre o nome
 * do Lucide. Continua tree-shakeable, porque são re-exports diretos.
 *
 * Este é um recorte do que a Arena usa, não o barril completo do design
 * system — acrescente aqui quando precisar de um ícone novo.
 *
 * @see https://lucide.dev/icons
 */

// Navegação e seções
export {
  Swords as ArenaIcon,
  Wrench as ToolsIcon,
  SlidersHorizontal as SlidersIcon,
  ClipboardCheck as AnnotateIcon,
  FlaskConical as RunsIcon,
  Compass as HomeIcon,
  Settings2 as SettingsIcon,
  Menu as MenuIcon,
  PanelLeft as PanelLeftIcon,
  Download as DownloadIcon,
  HardDrive as DiskIcon,
  FolderSearch as FileIcon,
  Check as CheckIcon,
  ChevronRight as ChevronRightIcon,
  ArrowLeft as BackIcon,
  X as XIcon,
} from "lucide-react";

// Ações
export {
  Send as SendIcon,
  Trash2 as TrashIcon,
  Plus as PlusIcon,
  Save as SaveIcon,
  RotateCcw as UndoIcon,
  CornerDownLeft as EnterKeyIcon,
} from "lucide-react";

// Estado e feedback
export {
  TriangleAlert as AlertTriangleIcon,
  CircleAlert as AlertCircleIcon,
  CircleCheck as CheckCircleIcon,
  LoaderCircle as SpinnerIcon,
} from "lucide-react";

// Dados e métricas
export {
  Gauge as GaugeIcon,
  Timer as TimerIcon,
  Cpu as CpuIcon,
  Hash as HashIcon,
  MessageSquare as MessageIcon,
  Zap as BoltIcon,
  Sparkles as SparklesIcon,
  Terminal as TerminalIcon,
  Copy as CopyIcon,
  Layers as LayersIcon,
  /*
   * `Shuffle` para o Relay: duas setas que se cruzam e trocam de faixa. E o
   * desenho do que a tela faz — o turno passa de uma perna para a outra — e
   * distingue de `Layers`, que fica com Routing porque la o objeto e a curva
   * empilhada de politicas.
   */
  Shuffle as RelayIcon,
  Search as SearchIcon,
  Play as PlayIcon,
  Scale as JudgeIcon,
  Users as AnnotatorsIcon,
  GitCommitHorizontal as CommitIcon,
  Fingerprint as FingerprintIcon,
  /*
   * `BookOpen` para os documentos, e nao `FileText`: o que a tela entrega e uma
   * SEQUENCIA que se le do inicio ao fim, nao um arquivo que se abre. `HelpCircle`
   * seria pior ainda — sugere "estou perdido", e o passo a passo e o caminho
   * normal, nao o socorro.
   */
  BookOpen as DocsIcon,
  /*
   * `KeyRound` para as credenciais. `Lock` diria "protegido" — a tela nao
   * protege nada, ela GUARDA a chave; e `Shield` prometeria uma garantia de
   * seguranca que uma chave em `os.environ` nao tem.
   */
  KeyRound as KeyIcon,
  /*
   * `ExternalLink` marca o que SAI da plataforma — o console do provedor, a
   * pagina do repositorio no Hugging Face. Sem o glifo, um link que abre outra
   * aba e indistinguivel de navegacao interna, e a pessoa perde o lugar.
   */
  ExternalLink as ExternalLinkIcon,
  /*
   * `Boxes` para o catalogo de pesos: uma pilha de caixas e o que um repositorio
   * de modelo e. `Package` sugeriria pacote de software, e `Cloud` prometeria
   * inferencia remota, que nao e o que a busca faz.
   */
  Boxes as HubIcon,
} from "lucide-react";
