// Tipos das respostas da API Django. Espelham os serializers do backend:
// mudou um serializer, atualize aqui.

export type Papel = 'ADMIN' | 'DOCENTE' | 'DISCENTE' | 'AUDITOR';

/** JSON arbitrário (snapshots de auditoria, por exemplo). */
export type ValorJson =
  | string
  | number
  | boolean
  | null
  | ValorJson[]
  | { [chave: string]: ValorJson };

/** agronomia.CulturaSerializer */
export interface Cultura {
  id: number;
  nome: string;
  variedade: string | null;
}

/** agronomia.TalhaoSerializer */
export interface Talhao {
  id: number;
  nome: string;
  area_m2: number;
  coordenadas: string | null;
  unidade: number;
}

export type StatusCiclo = 'PLANEJADO' | 'ATIVO' | 'COLHIDO' | 'CANCELADO';

/** agronomia.CicloCultivoSerializer */
export interface Ciclo {
  id: number;
  unidade: number;
  talhao: number;
  cultura: number;
  data_inicio: string;
  data_fim_prevista: string;
  status: StatusCiclo;
  /** Endereço público do QR Code: /rastreabilidade/<codigo_publico> */
  codigo_publico: string;
  cultura_nome: string;
  cultura_variedade: string;
  talhao_nome: string;
  unidade_nome: string;
}

/** Campos graváveis de um ciclo (POST/PUT). */
export interface CicloInput {
  talhao: number;
  cultura: number;
  data_inicio: string;
  data_fim_prevista: string;
  status?: StatusCiclo;
}

export type TipoRegisto = 'REGA' | 'INSUMO' | 'OBSERVACAO' | 'COLHEITA' | 'OUTRO';

/** caderno.RegistoCampoSerializer */
export interface RegistoCampo {
  id: number;
  unidade: number;
  ciclo: number;
  autor: number;
  data_registo: string;
  tipo: TipoRegisto;
  tipo_display: string;
  descricao: string;
  quantidade: string | null;
  /** URL assinada com validade; links novos a cada consulta à API */
  anexo: string | null;
  autor_nome: string;
  talhao_nome: string;
  cultura_nome: string;
}

/** caderno.UsuarioListSerializer */
export interface UsuarioResumo {
  id: number;
  username: string;
  email: string;
  role: Papel;
}

/** caderno.UnidadeSerializer */
export interface Unidade {
  id: number;
  nome: string;
  cnpj_ou_codigo: string | null;
  cidade: string | null;
  ativo: boolean;
  criado_em: string;
  usuarios: UsuarioResumo[];
  total_usuarios: number;
}

/** accounts.UserSerializer */
export interface Usuario extends UsuarioResumo {
  first_name: string;
  last_name: string;
  is_superuser: boolean;
}

/** agronomia.DashboardStatsView */
export interface DashboardStats {
  unidade_nome: string;
  total_talhoes: number;
  culturas_cadastradas: number;
  ciclos_ativos: number;
  total_diario: number;
  ultimas_atividades: RegistoCampo[];
}

/** caderno.RegistoPublicoSerializer: registro sem identificar o autor (LGPD) */
export type RegistoPublico = Omit<RegistoCampo, 'autor' | 'autor_nome'>;

/** caderno.RelatorioCicloSerializer (página pública do QR Code) */
export interface RelatorioCiclo {
  id: number;
  cultura_nome: string;
  talhao_nome: string;
  area_m2: number;
  data_inicio: string;
  data_fim_prevista: string;
  status: StatusCiclo;
  registos: RegistoPublico[];
}
