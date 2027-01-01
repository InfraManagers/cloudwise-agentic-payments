import type {
  Authorization,
  Company,
  PaymentProgress,
  PurchaseResult,
  PurchaseRules,
  PurchaseRun,
  Task,
  TaskInput,
} from './types';

export class ApiError extends Error {
  /** Código HTTP, ou 0 quando nenhuma resposta chegou. */
  readonly status: number;
  /** Causa para uso do código. A API do Buyer ainda não a informa. */
  readonly reason: string | undefined;

  constructor(status: number, message: string, reason?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.reason = reason;
  }

  /** A operação pode ter acontecido no servidor mesmo parecendo falha. */
  get outcomeUnknown(): boolean {
    return this.status === 0 || this.status >= 500;
  }
}

/** Só existe na fonte simulada: as regras reais ficam no backend. */
export interface SimulationControls {
  getRules(): PurchaseRules;
  saveRules(rules: PurchaseRules): void;
  getLoseNextConfirmation(): boolean;
  setLoseNextConfirmation(value: boolean): void;
}

export interface CloudWiseApi {
  /** Nulo quando a pessoa ainda não cadastrou uma empresa. */
  getCompany(): Promise<Company | null>;
  registerCompany(name: string): Promise<Company>;
  createTask(input: TaskInput): Promise<Task>;
  getTask(taskId: string): Promise<Task>;
  /** Pede a compra ao agente. Ele só paga dentro do limite automático. */
  runPurchase(taskId: string): Promise<PurchaseRun>;
  approve(
    taskId: string,
    orderId: string,
    authorizationId: string,
  ): Promise<Authorization>;
  execute(
    taskId: string,
    orderId: string,
    authorizationId: string,
  ): Promise<PaymentProgress>;
  getPayment(taskId: string, orderId: string): Promise<PaymentProgress>;
  /** Procura o pagamento já enviado. Nunca cria outro. */
  confirm(taskId: string, orderId: string): Promise<PurchaseResult>;
  getResult(taskId: string, orderId: string): Promise<PurchaseResult>;
  readonly simulation?: SimulationControls;
}
