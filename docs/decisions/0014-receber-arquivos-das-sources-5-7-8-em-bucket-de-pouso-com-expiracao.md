---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-04
---

# 0014. Receber os arquivos das sources 5, 7 e 8 num bucket de pouso separado da camada bruta, com expiração

## Contexto e problema

As sources 5, 7 e 8 entregam arquivo, que alguém da empresa grava no S3 ([infrastructure design, seção 8.1](../design/infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada)). O arquivo chega antes de a função de extração validar o contrato e descartar a coluna que o contrato não declara. O [contrato por source](../design/lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato) não declara dado pessoal nessas três sources, mas o arquivo cru pode trazer uma coluna de identificação que ninguém declarou. A camada bruta só pode receber o que o contrato aceitou, já mascarado ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)), e tem Object Lock de 5 anos no bucket inteiro ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)). Onde o arquivo cru pousa, e por quanto tempo fica?

## Forças da decisão

- O dado pessoal é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). O que o contrato não declara só existe em memória ([security design, seção 2](../design/security-design/README.md#2-princípios)).
- A camada bruta não se reescreve, e a trava de exclusão dela vale para o bucket inteiro. O S3 Object Lock só funciona num bucket com versionamento, e depois de ligado não se desliga o Object Lock nem se suspende o versionamento ([AWS, Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-configure.html)).
- O arquivo cru precisa existir em algum lugar até a função lê-lo, e a verificação diária de atraso usa a data de modificação do objeto ([infrastructure design, seção 8.2](../design/infrastructure-design/rede-e-chegada-dos-arquivos.md#deteccao-da-chegada)).
- Quem entrega o arquivo é uma área da empresa, e cada uma só pode gravar na sua source ([security design, seção 8.1](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)).

## Opções consideradas

- **Opção 1: gravar o arquivo direto na camada bruta.** Um bucket só. Mas a camada bruta guarda Parquet já mascarado, e o arquivo cru, sem validação, ficaria preso pelo Object Lock por 5 anos, inclusive uma coluna que ninguém declarou. Prende por 5 anos um dado que o contrato não aceitou.
- **Opção 2: um bucket só, com dois prefixos (pouso e bruta).** O Object Lock e o versionamento valem para o bucket inteiro. O prefixo de pouso também teria versões antigas, e a expiração delas passaria a depender de uma regra a mais. Um prazo de retenção padrão ligado no bucket, em qualquer momento, travaria também o pouso. O apagamento definitivo do que deve ser descartável fica mais fraco e mais fácil de errar.
- **Opção 3: bucket de pouso próprio, sem versionamento e sem Object Lock, com expiração por ciclo de vida.** O arquivo cru fica num lugar descartável. Num bucket sem versionamento, a expiração remove o objeto de forma permanente ([AWS, expiração de objetos](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html)). Custa um bucket a mais e uma política por prefixo.

## Decisão

Opção escolhida: "Opção 3", porque é a única em que o arquivo cru pousa num lugar que se apaga de verdade, sem enfraquecer a trava da camada bruta. O guia da AWS para camadas de data lake chega à mesma separação: pede bucket próprio para uma landing zone quando o dado sensível precisa ser mascarado antes de ir à camada bruta ([AWS, landing zone](https://docs.aws.amazon.com/prescriptive-guidance/latest/defining-bucket-names-data-lakes/landing-zone-naming-structure.html), lida só pelo resultado da busca 🧭).

- **Bucket de pouso:** sem versionamento e sem Object Lock. Cada source tem um prefixo, e o papel de quem grava só escreve no prefixo da sua source, sem leitura e sem acesso a outro prefixo nem à camada bruta. Só a função de extração lê. O mesmo vale na homologação, com o seu bucket de pouso ([infrastructure design, seção 4.2](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao)).
- **Expiração:** regra de ciclo de vida em dias inteiros, a partir da criação do objeto, por prefixo. O número de dias é premissa 🧭 do projeto, com a Compliance podendo reabri-la ([security design, ponto 25](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)). O valor adotado está no [documento de infraestrutura](../design/infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada), e esta ADR não o repete.
- **Piso do prazo:** a expiração precisa ser maior que a maior janela de atraso das três sources (D+4), porque a verificação diária de atraso usa a data de modificação do objeto. Um objeto expirado parece arquivo que não chegou. Se a Compliance fixar um prazo menor, a função registra a chegada (nome e data, sem dado de negócio) nos metadados antes da expiração 🧭.
- **Prazo é teto aproximado:** o S3 não garante o instante da remoção, e a AWS avisa que a exclusão pode levar dias ou semanas depois da data da regra e recomenda não depender só do ciclo de vida para exclusão com prazo fixo ([AWS, expiração de objetos](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html)). Depois da data de expiração o objeto não é cobrado. A verificação de que nada passou do prazo, por inventário do S3 🧭, é detalhe de implementação.

## Consequências

### Positivas

- O arquivo cru nunca entra num bucket com trava de exclusão. A camada bruta continua só com dado validado e mascarado.
- A expiração remove o objeto de forma permanente, sem versões antigas para cuidar.
- A política de escrita por prefixo e a expiração valem num bucket que só tem esse papel.

### Negativas

- Um bucket a mais por ambiente (produção e homologação) e uma regra de expiração a manter.
- A remoção não tem hora marcada. A exclusão efetiva pode vir depois da data da regra.
- O arquivo cru fica em repouso até expirar, o que abre uma exceção temporária à regra de que o payload bruto só existe em memória ([security design, seção 2](../design/security-design/README.md#2-princípios)). A Opção 3 reduz o alcance da exceção a um bucket descartável, sem eliminá-la.
- O prazo ainda não existe, e a base legal da guarda dele é da Compliance.
- A checagem de atraso depende de o prazo ser maior que D+4, ou da função registrar a chegada.

## Mais informações

Gatilho de revisão: a Compliance fixar o prazo, ou a assessoria e o administrador do fundo passarem a gravar direto por SFTP, o que muda a política de escrita ([infrastructure design, seção 8.1](../design/infrastructure-design/rede-e-chegada-dos-arquivos.md#bucket-de-entrada)). A decisão de validar antes de guardar na camada bruta está na [ADR 0015](./0015-validar-o-dado-antes-da-camada-bruta.md).
