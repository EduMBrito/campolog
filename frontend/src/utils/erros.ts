import axios, { type AxiosResponse } from 'axios';

/**
 * Resposta HTTP contida no erro, se o servidor chegou a responder.
 * `undefined` significa falha de rede (sem conexão, timeout) ou erro não-HTTP.
 */
export function respostaDoErro(error: unknown): AxiosResponse | undefined {
  return axios.isAxiosError(error) ? error.response : undefined;
}

/** Detalhe para log no console: corpo da resposta do servidor ou a mensagem do erro. */
export function detalheDoErro(error: unknown): unknown {
  const resposta = respostaDoErro(error);
  if (resposta) return resposta.data;
  return error instanceof Error ? error.message : error;
}
