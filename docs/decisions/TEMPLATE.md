---
Status: Em vigor | Depreciada
Versão: 1.0
Atualizado em: AAAA-MM-DD
---

# NNNN. Título curto da decisão

## Contexto e problema

Descreva o contexto e o problema em algumas frases. Pode ser formulado como uma pergunta.

## Forças da decisão

- Primeira força, com o link para o ID da restrição ou da regra que a sustenta (enquanto o alvo não tem ID, o link leva à âncora do título; ver [referências cruzadas](../referencias-cruzadas.md))
- Segunda força

## Opções consideradas

- **Opção 1:** o que é, o que ganha e o que custa.
- **Opção 2:** o que é, o que ganha e o que custa.
- **Opção 3:** o que é, o que ganha e o que custa.

## Decisão

Opção escolhida: "Opção X", porque [justificativa: resolve a força relevante | é a única que atende a restrição Y | ...].

## Consequências

### Positivas

- Consequência boa 1
- Consequência boa 2

### Negativas

- Consequência ruim 1
- Consequência ruim 2

## Custo mensal *(opcional, para decisão que escolhe serviço ou ferramenta paga)*

Valor da escolha no v1, em R$ por mês, comparado com o teto base (~R$ 301 mil) e com o conservador (~R$ 95 mil) do [orçamento do contexto de negócio](../intention/business-context.md#orcamento-teto-plataforma). Cada preço diz se foi conferido na tabela oficial do provedor ou se é premissa 🧮, e as premissas de câmbio e de volume ficam no [documento de infraestrutura](../design/infrastructure-design/README.md).

## Mais informações *(opcional)*

Links, discussões relacionadas, gatilhos de revisão, ou como confirmar que a decisão foi implementada corretamente.

---

**Convenção de numeração:** arquivos em `docs/decisions/` seguem `NNNN-titulo-em-kebab-case.md`, com `NNNN` zero-padded (4 dígitos), em um pool único e sequencial, independente de a decisão ser sobre intenção, design ou plano do projeto. O número nunca é reciclado. Para mudar uma decisão, cria-se uma ADR nova, que cita a antiga em "Contexto e problema", e a ADR antiga só tem o `Status` alterado para "Depreciada" (a `Versão` e o `Atualizado em` acompanham), preservando o histórico e as referências antigas. Enquanto a decisão ainda não foi implementada, a ADR pode ser reescrita no lugar, com a `Versão` subida e a revisão registrada em "Mais informações".
