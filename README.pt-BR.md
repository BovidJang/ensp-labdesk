<div align="center">

# ensp-labdesk

**Monte um laboratório no eNSP a partir de um enunciado ou diagrama, teste a conectividade e receba um relatório para consulta offline.**

[Inglês](README.md) · [Chinês simplificado](README.zh-CN.md) · [Espanhol](README.es.md) · [Japonês](README.ja.md) · [Alemão](README.de.md) · **Português (Brasil)**

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![eNSP](https://img.shields.io/badge/eNSP-1.2-red)
![MCP](https://img.shields.io/badge/MCP-stdio-black)

[Início rápido](#início-rápido) · [Primeiro laboratório](#primeiro-laboratório) · [Fluxo de trabalho](#fluxo-de-trabalho) · [Como ler o relatório](#como-ler-o-relatório) · [Referência de ferramentas](#referência-de-ferramentas) · [Solução de problemas](#solução-de-problemas)

</div>

O ensp-labdesk é um servidor MCP local para Windows. Envie ao agente o enunciado ou uma captura do diagrama de rede. Ele prepara uma proposta de topologia para você revisar no navegador. **O agente só pode criar ou alterar o projeto depois que você aprovar os dispositivos, as portas e os endereços.**

![Relatório de exemplo com as redes da matriz e da filial, a validação da topologia e dois testes de conectividade](docs/images/report-overview-pt-BR.png)

*As duas imagens usam dados de exemplo e uma tradução para o português da interface em chinês. No relatório, selecione um dispositivo para ver as alterações ou um enlace para conferir as duas pontas.*

## Início rápido

### Requisitos

- Use uma área de trabalho interativa do Windows com um navegador padrão. O projeto requer Windows 8.1 ou superior e Python 3.10 ou superior. Os comandos de instalação usam Git.
- Instale o eNSP e localize `eNSP_Client.exe`. O desenvolvimento e os testes foram feitos com o **eNSP 1.2.00.510**.
- O exemplo de dois roteadores, os dispositivos sem fio e alguns firewalls requerem uma versão compatível do VirtualBox e as imagens dos dispositivos. Instale esses componentes separadamente e verifique se os equipamentos iniciam manualmente no eNSP.

### Instalação

Abra o PowerShell na pasta em que deseja colocar o repositório. Os exemplos usam `D:\agent`.

```powershell
git clone https://github.com/BovidJang/ensp-labdesk.git
Set-Location ensp-labdesk
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Defina `D:\agent` como diretório de trabalho do agente. Mantenha `ensp-labdesk` e `labs` no mesmo nível. Nenhuma das pastas pode conter a outra.

### Conectar o agente

Se o cliente usa `mcpServers`, adicione a entrada abaixo à configuração existente. Ajuste `command`, `ENSP_HOME` e `ENSP_WORKSPACE` para os caminhos da sua máquina. Para outros clientes stdio, informe o mesmo executável, os argumentos e as variáveis de ambiente.

```json
{
  "mcpServers": {
    "ensp-labdesk": {
      "command": "D:\\agent\\ensp-labdesk\\.venv\\Scripts\\python.exe",
      "args": ["-B", "-m", "ensp_labdesk"],
      "env": {
        "ENSP_HOME": "D:\\eNSP",
        "ENSP_WORKSPACE": "D:\\agent\\labs"
      }
    }
  }
}
```

Recarregue o servidor MCP no cliente e peça ao agente para verificar a conexão sem iniciar o laboratório.

> Execute ensp_status e list_models. Diga se o eNSP foi encontrado, onde os laboratórios serão salvos e se o modelo AR2220 está disponível.

Confira se `installed=true`, se `workspace` aponta para a pasta `labs` esperada e se a lista inclui `AR2220`. Com o eNSP fechado, é normal receber `running=false`.

<details>
<summary>Variáveis de ambiente e teste de inicialização manual</summary>

| Variável | Configuração |
| --- | --- |
| `ENSP_HOME` | Diretório que contém `eNSP_Client.exe`. Necessário para localizar e executar o simulador. |
| `ENSP_WORKSPACE` | Prefira um caminho absoluto. Por padrão, usa a pasta `labs` dentro do diretório de inicialização ou ao lado do repositório quando iniciado de dentro dele. Se o diretório já se chama `labs`, ele é usado diretamente. |
| `VBOX_MANAGE` | Caminho completo opcional de `VBoxManage.exe`. O servidor também verifica as entradas do VirtualBox no Registro do Windows e o local padrão em `Program Files`. |
| `ENSP_START_XY` | Coordenadas opcionais `x,y` do botão de inicialização em relação ao canto superior esquerdo da moldura externa da janela. Omita para detectar automaticamente. |

Execute `.\.venv\Scripts\python.exe -B -m ensp_labdesk` na raiz do repositório. O servidor stdio aguarda dados do cliente e pode ficar sem exibir mensagens. Pressione `Ctrl+C` para encerrar o teste manual e verifique a conexão no cliente.

</details>

## Primeiro laboratório

Copie o pedido abaixo e envie ao agente.

> Crie no eNSP um laboratório chamado two-routers. Conecte dois roteadores AR2220, AR1 e AR2, pelas interfaces GE0/0/0.
> Atribua 10.0.0.1/30 ao AR1 e 10.0.0.2/30 ao AR2.
> Mostre a topologia proposta, o plano e as premissas. Abra a página de revisão e aguarde minha aprovação. Antes de recarregar o eNSP, lembre-me de salvar o trabalho e peça minha autorização para fechar a janela atual.
> Faça ping do AR1 para o AR2 e do AR2 para o AR1. Compare a topologia real com o plano e entregue um relatório HTML offline com os dois resultados.

![Prévia somente para leitura com as interfaces GE0/0/0, os endereços previstos e os testes de ping nos dois sentidos](docs/images/topology-preview-pt-BR.png)

*Os pontos vermelhos indicam portas previstas. O link no chat abre uma prévia somente para leitura. Registre sua decisão na página de revisão que o agente abre separadamente no navegador.*

1. **Revise a topologia.** Confira as portas e os endereços IP nas duas pontas. Para pedir ajustes, use o botão da esquerda no rodapé e descreva as mudanças no chat. Para aprovar, marque a caixa de seleção, clique no botão azul à direita e avise o agente.
2. **Salve o trabalho atual.** A recarga força o encerramento do eNSP e descarta as alterações não salvas. Salve antes de autorizar. Se o nome do projeto não aparecer no título da janela, confira também o diagrama.
3. **Abra o relatório.** Confira a validação estática, a comparação com o plano e os dois resultados de ping. Neste exemplo, o arquivo fica em `D:\agent\labs\two-routers\two-routers.report.html`. O `reportLink` aponta para um arquivo local. Para compartilhar com outro computador, copie o HTML.

## Fluxo de trabalho

```mermaid
flowchart LR
  A[Pedido] --> B[Proposta] --> C{Revisão}
  C -->|Ajustar| B
  C -->|Aprovar| D[Criar e validar] --> E[Iniciar e configurar] --> F[Testar e relatar]
```

### Como o agente executa o laboratório

1. **Preparar o plano.** Chame `plan_reference` com `<nome>.topo`, o pedido completo sem informações confidenciais, o resumo e as premissas. Essa etapa gera apenas o plano e a prévia. Nas próximas chamadas, use `topo` como `topo_path` e `taskId` como `task_id`.
2. **Aguardar a revisão.** Mostre todo o `previewMarkdown` no chat, chame `plan_review` e aguarde a resposta do usuário. Nunca clique em nome dele, simule a aprovação ou consulte o estado em um ciclo. Aguarde a aprovação antes de criar ou alterar o projeto, iniciar dispositivos, configurar, validar ou gerar o relatório.
3. **Confirmar a versão.** Após a resposta, verifique `reviewStatus=approved` com `task_status`. Use `plan_confirm(accepted=true)` para um plano novo da sessão atual. Em caso de recusa, pergunte quais ajustes são necessários e submeta a nova versão à revisão.
4. **Montar a topologia.** Use `topo_create` para um projeto novo ou edite o existente. Mantenha as coordenadas e portas aprovadas. Execute `topo_validate` e compare com `topo_diff`. Alterar o arquivo invalida o vínculo com a janela anterior e os resultados dos testes.
5. **Iniciar e configurar.** Com autorização para fechar a janela atual, chame `ensp_reload_topo(confirm_close=true)`. Se `requiresProjectConfirmation=true`, peça ao usuário para conferir o diagrama antes de passar `confirm_project=true` a `ensp_start_devices`. Verifique se os consoles estão prontos antes de usar `device_push_config`.
6. **Verificar e entregar.** Para um plano estruturado, use `lab_verify`. Confira `ok`, `errorCode` e `verification.passed` separadamente. Corrija as falhas e repita os testes. Após a aprovação nos testes, chame `write_task_report` e envie `reportLink` ao usuário.

**Para retomar um plano salvo**, use `task_status(refresh_preview=true)`, mostre a prévia completa e abra a página de revisão novamente. Aguarde a resposta e confira `reviewStatus=approved` com `task_status`. Após reiniciar o servidor, use `task_resume(accepted=true)`, guarde o novo `taskId`, recarregue o projeto existente e repita os testes. Siga `allowedActions` e `recommendedAction`.

## Recursos e limites

| Área | O que o agente e o servidor fazem | O que você faz |
| --- | --- | --- |
| Diagrama de referência | O agente interpreta o enunciado ou a captura. O servidor desenha a proposta, edita o projeto e verifica portas e endereços. | Revise no navegador os modelos, as interfaces e as sub-redes sugeridas. |
| Roteadores e switches | Iniciam os dispositivos em segundo plano sem mover o mouse. Configuram e salvam pelo console e leem as respostas. | Mantenha o eNSP aberto sem minimizar e feche caixas de diálogo que bloqueiem a operação. |
| Terminais e rede sem fio | PC, Server, Client e STA aceitam endereço, máscara e gateway. O STA só permite conexão sem fio. | Teste a conectividade manualmente em laboratórios sem console. |
| Cloud e Server | Adicionam dispositivos e configuram as propriedades de topologia compatíveis. | Associe o Cloud a uma placa de rede física e configure os serviços DNS, HTTP e FTP do Server no eNSP. |

Use `list_models` para consultar os modelos, os intervalos de interfaces e o suporte a console.

## Diretório do laboratório

Para uma tarefa nova, `two-routers.topo` corresponde a `labs\two-routers\two-routers.topo`. Subpastas especificadas e projetos antigos sem subpasta mantêm os caminhos originais. Use `workspace` de `ensp_status` como raiz e os caminhos absolutos `taskDir` e `topo` de `plan_reference` para a tarefa.

| Arquivo | Conteúdo |
| --- | --- |
| `<name>.preview.html` | Prévia offline somente para leitura, com zoom, movimentação e impressão |
| `<name>.plan.json` | Requisitos, plano, premissas e confirmação. Reiniciar o servidor exige nova revisão |
| `<name>.topo` | Projeto editável do eNSP criado após a aprovação |
| `<name>.journal.jsonl` | Alterações de topologia, inicialização, configurações, comandos e testes |
| `<name>.report.html` | Relatório independente com ícones, estilos, scripts e dados incorporados |
| `ui-buttons.json` | Posição do botão de inicialização e tamanho da janela para o modo de mensagens do Windows |

**Mantenha todos os arquivos do laboratório no respectivo `taskDir`.** Antes da primeira chamada, processe imagens em `labs\<nome>\`. A regra vale para capturas, recortes, scripts, configurações, pontes, registros, dependências temporárias e caches. Execute os utilitários na pasta da tarefa com `python -B`. Mantenha esses arquivos fora do repositório MCP, de `.tmp` e de `.venv`. Não instale dependências do laboratório no ambiente MCP. O servidor bloqueia gravações fora da raiz ou por links que redirecionem a escrita. O agente deve aplicar as mesmas regras aos comandos externos.

### Como ler o relatório

- **Resumo.** Consulte testes aprovados e pendentes, conectividade recente, problemas e o pedido original. Selecione um resultado com link para abrir os testes do dispositivo.
- **Mapa.** Alterne entre a visão com anotações e as coordenadas originais do eNSP. Verde indica que a conexão física e o protocolo estão ativos, vermelho indica que pelo menos um está inativo e cinza indica estado desconhecido. Selecione um enlace para conferir portas, endereços, VLANs e fontes nas duas pontas.
- **Dispositivos.** Pesquise por nome, IP, VLAN ou protocolo. Selecione o dispositivo para ver valores anteriores e atuais, comandos, resultados de salvamento, configuração e testes. Os indicadores azuis contam registros de alterações, inclusive tentativas sem sucesso.

A exportação usa `collect_live=true` por padrão e consulta apenas o projeto vinculado. A prioridade dos endereços é o resumo atual das interfaces, seguido da configuração em execução e dos comandos bem-sucedidos. Os parâmetros dos terminais vêm do projeto. Anotações do plano e registros anteriores à edição da topologia servem como histórico. A sessão autorizada pode recuperar o link com `task_status` enquanto o projeto entregue permanecer inalterado.

## Referência de ferramentas

Expanda os grupos para consultar as 35 ferramentas. Respeite `allowedActions`, `mustStop` e `requiresUserConfirmation`. Confira os argumentos completos no cliente.

<details>
<summary>Ambiente, revisão e recuperação (10 ferramentas)</summary>

| Ferramenta | Função |
| --- | --- |
| `ensp_status` | Mostra a raiz dos laboratórios, o caminho do cliente, o processo, as janelas e as portas de console abertas entre 2000 e 2099. |
| `list_models` | Lista modelos, intervalos de interfaces e suporte a console. |
| `plan_reference` | Registra o plano e retorna `taskId`, `topo`, `taskDir`, `previewHtml` e `previewMarkdown`. |
| `plan_review` | Abre ou reutiliza a página local temporária de revisão no navegador padrão. |
| `plan_confirm` | Registra a aprovação do usuário para a versão atual. `accepted=false` revoga a autorização. |
| `task_status` | Por padrão, apenas consulta o estado. `refresh_preview=true` recria somente a prévia e preserva o plano, o projeto e a autorização. |
| `task_resume` | Após reiniciar o servidor e repetir a revisão, fornece um novo ID de tarefa e descarta o vínculo anterior com a janela e a verificação anterior. |
| `task_checkpoint` | Salva a topologia em disco e suas anotações com `title` opcional. Retorna `checkpointId`. |
| `task_rollback` | Com autorização, use `confirm=true` e `checkpoint_id` para criar uma cópia de segurança e restaurar o ponto escolhido. |
| `task_reset` | Com autorização e `confirm=true`, cria uma cópia de segurança e uma topologia vazia. Preserva requisitos e pontos de restauração. |

Os pontos de restauração abrangem apenas os arquivos em disco. Restaurar ou redefinir o projeto preserva a memória das máquinas virtuais e a configuração em execução. Recarregue o projeto em seguida. Edições comuns e mudanças de nome preservam o histórico. Restaurar, redefinir ou substituir o arquivo externamente inicia um novo histórico.

</details>

<details>
<summary>Criação, edição e validação da topologia (13 ferramentas)</summary>

| Ferramenta | Função |
| --- | --- |
| `topo_create` | Cria um projeto vazio. Se o projeto já existir, continue a editá-lo. |
| `topo_add_devices` | Adiciona dispositivos com `name`, `model` e coordenadas centrais opcionais `x` e `y`. |
| `topo_connect` | Conecta `left` e `right`. Use `leftPort` e `rightPort` com `GE0/0/0`, `GigabitEthernet0/0/0` ou `G0/0/0`, ou omita os campos para escolher portas livres. Portas seriais não se conectam a portas Ethernet. |
| `topo_set_terminal` | Atualiza um terminal. Aceita máscaras como `24` ou `255.255.255.0`. |
| `topo_set_terminals` | Valida todo o lote `terminals` antes de gravá-lo de uma só vez. |
| `topo_update_device` | Seleciona por `name` e altera `new_name`, coordenadas ou `terminal` sem perder o ID nem os enlaces. |
| `topo_disconnect` | Desconecta um enlace identificado de forma única. Diferencie enlaces paralelos com `left_port` e `right_port`. |
| `topo_remove_device` | Após a confirmação, use `name` e `confirm=true` para remover o dispositivo e seus enlaces. |
| `topo_inspect` | Lê do disco os dispositivos, portas de console, interfaces livres, parâmetros dos terminais e enlaces. |
| `topo_validate` | Verifica dispositivos, consoles, ocupação de portas, enlaces, endereços e gateways. |
| `topo_diff` | Compara o projeto com `expected`, com o plano estruturado salvo ou com um diagrama Mermaid simples. |
| `topo_auto_layout` | Organiza os dispositivos em camadas. O padrão é `columns=4`. |
| `topo_add_label` | Insere uma anotação nativa `txttip` com `text`, `x` e `y`. Um SVG separado requer `export_svg=true`. |

PC, Server, Client e STA aceitam `ip`, `mask` e `gateway`. Os três primeiros também aceitam `dns1`. Apenas PC aceita `dns2` e `dhcp`. Campos omitidos mantêm os valores anteriores. Uma string vazia limpa o endereço e `dhcp=false` desativa a atribuição automática. Configure as interfaces de roteadores e switches com `device_push_config`.

</details>

<details>
<summary>Inicialização, consulta e configuração de dispositivos (6 ferramentas)</summary>

| Ferramenta | Função |
| --- | --- |
| `ensp_reload_topo` | Com permissão, força o encerramento do cliente atual e abre o projeto. Requer `confirm_close=true`. |
| `ensp_start_devices` | Inicia em segundo plano com espera padrão de 120 segundos. Confira `ready`, `allReady`, `failures` e `restarts`. |
| `device_status_batch` | Consulta consoles do projeto atual. Use `targets` para limitar a seleção. Lê até quatro consoles em paralelo e processa cada porta em sequência. |
| `device_exec` | Em um projeto aprovado e iniciado, defina `target` pelo nome ou pela porta de console. Aceita apenas `display`, `dis` ou `return`, um comando por linha. |
| `device_push_config` | Entra na visão do sistema, envia os comandos em sequência e salva por padrão. Omita `system-view`, `return` e `save`. A execução para ao ocorrer um erro. Comandos anteriores podem já ter surtido efeito. |
| `device_save_config` | Salva a configuração em execução sem reenviar comandos. |

Com `start_x=-1` e `start_y=-1`, o Windows PowerShell tenta primeiro o `InvokePattern` do UI Automation. Se a barra personalizada não disponibilizar um botão acionável, o servidor envia mensagens diretamente à janela do eNSP. Ele reaproveita ou mede novamente a posição conforme o tamanho da área do cliente. Informe as duas coordenadas ou defina `ENSP_START_XY` para usar mensagens diretamente. Em caso de tempo esgotado ou resultado incerto do UIA, a operação é interrompida para evitar um segundo acionamento.

`startMethod` indica `uia` ou `win32`. `mouse=false` confirma que o mouse não foi movido. Outras janelas podem cobrir o eNSP. Mantenha um único cliente aberto sem minimizar. A limpeza se limita a clones com nome reconhecido e UUID correspondente ao dispositivo do projeto. Modelos como `AR_Base` são preservados. Um roteador travado na inicialização pode passar por uma nova tentativa com seu próprio clone.

</details>

<details>
<summary>Testes, verificação e entrega (6 ferramentas)</summary>

| Ferramenta | Função |
| --- | --- |
| `device_probe` | Faz ping em um endereço IPv4 do laboratório ou consulta `interface`, `route`, `vlan`, `arp` ou `config` por meio de `checks`. |
| `device_verify` | Verifica um dispositivo com `ping` ou `expect`. Procura o texto literal na saída após ocultar dados sensíveis. |
| `lab_verify` | Reúne a validação estática, a comparação com o plano, os testes previstos e adicionais e `manual_results`. |
| `lab_snapshot` | Salva o estado em JSON e o diagrama anotado em SVG. Com autorização, use `screenshot=true` e `confirm_capture=true` para capturar apenas a janela vinculada. |
| `report_preview` | Retorna o HTML sem gravar arquivos nem alterar a etapa. O padrão é `collect_live=false`. |
| `write_task_report` | Retorna o caminho absoluto `report` e o link local `reportLink`. Acrescente observações com `problems`. |

- O destino do ping deve constar nos terminais atuais, nas interfaces configuradas com sucesso ou nos campos `expected.devices[].ip` ou `expected.checks[].ping` do plano aprovado. Uma perda parcial gera uma nova tentativa. A resposta final deve ser válida e indicar perda zero, como `0.00%`. Uma simples consulta de estado não conclui a verificação.
- `lab_verify(snapshot=true)` também salva JSON e SVG. Adicione `confirm_capture=true` somente após autorização para capturar a tela. O relatório lista os nomes dos arquivos. **Capturas de tela e cópias originais do projeto mantêm os dados sensíveis visíveis.** Confira o conteúdo. O filtro de texto tem limitações, portanto evite credenciais de produção.
- Repita os testes após alterar a configuração. Somente com autorização explícita use `accept_incomplete=true` para exportar um relatório marcado como incompleto. A tarefa continua aberta.

</details>

### Exemplos de argumentos

<details>
<summary>Argumentos completos de plan_reference para dois roteadores</summary>

```json
{
  "topo_path": "two-routers.topo",
  "mermaid": "",
  "task_requirements": "Crie no eNSP um laboratório chamado two-routers. Conecte dois roteadores AR2220, AR1 e AR2, pelas interfaces GE0/0/0. Atribua 10.0.0.1/30 ao AR1 e 10.0.0.2/30 ao AR2. Mostre a topologia proposta, o plano e as premissas. Abra a página de revisão e aguarde minha aprovação. Antes de recarregar o eNSP, lembre-me de salvar o trabalho e peça minha autorização para fechar a janela atual. Faça ping do AR1 para o AR2 e do AR2 para o AR1. Compare a topologia real com o plano e entregue um relatório HTML offline com os dois resultados.",
  "summary": "Conecte a GE0/0/0 do AR1 (10.0.0.1/30) à GE0/0/0 do AR2 (10.0.0.2/30).",
  "assumptions": [],
  "expected": {
    "devices": [
      {"name": "AR1", "model": "AR2220", "x": 180, "y": 160},
      {"name": "AR2", "model": "AR2220", "x": 600, "y": 160}
    ],
    "links": [
      {"left": "AR1", "leftPort": "GE0/0/0", "right": "AR2", "rightPort": "GE0/0/0"}
    ],
    "checks": [
      {"target": "AR1", "ping": "10.0.0.2"},
      {"target": "AR2", "ping": "10.0.0.1"}
    ]
  },
  "drawing": {
    "title": "Dois roteadores · Exemplo",
    "notes": {"AR1": "Matriz", "AR2": "Filial"},
    "zones": [{"name": "Trânsito", "members": ["AR1", "AR2"], "subnet": "10.0.0.0/30"}],
    "linkLabels": [
      {"caption": "Ponto a ponto", "leftAddress": "10.0.0.1/30", "rightAddress": "10.0.0.2/30"}
    ]
  }
}
```

- Adapte os dados ao pedido real. Prefira `mermaid=""` com `expected.devices` e `expected.links`. Use as coordenadas centrais `x` e `y` da imagem ou omita-as para o posicionamento automático. Em diagramas Mermaid simples, envie o conteúdo sem delimitadores de código e mantenha os IDs, enlaces e rótulos coerentes com os dados estruturados.
- `drawing` controla apenas as anotações. Mantenha `linkLabels` na mesma ordem e com o mesmo tamanho de `expected.links`. Use `{}` para um enlace sem rótulo. `leftAddress` e `rightAddress` correspondem às pontas declaradas. Depois da montagem, configure as interfaces reais e inclua os dois sentidos do ping em `checks`.

</details>

<details>
<summary>Topologia esperada e verificação manual de um roteador e um PC</summary>

```json
{
  "devices": [
    {"name": "R1", "model": "AR2220"},
    {"name": "PC1", "model": "PC", "ip": "192.0.2.2", "mask": 24}
  ],
  "links": [{"left": "R1", "right": "PC1", "leftPort": "GE0/0/0"}],
  "checks": [
    {"target": "R1", "ping": "192.0.2.2", "expect": {"interface": "192.0.2.1/24"}}
  ],
  "manual": ["Conferir a tela do terminal"]
}
```

Os nomes dos dispositivos devem coincidir exatamente. Só são comparadas as propriedades indicadas. Omita `links` para pular a comparação ou use `links=[]` para exigir que não haja enlaces. Depois de conferir a tela, passe `manual_results={"Conferir a tela do terminal":true}` a `lab_verify` com o valor booleano correspondente ao resultado real.

Se o plano não declarar testes de dispositivos nem verificações manuais, o servidor pede a confirmação da conectividade em um laboratório só com terminais ou dos requisitos do laboratório se houver consoles. Copie as chaves de `manualRequired` para `manual_results` sem traduzi-las. Com apenas terminais, a inicialização pula a consulta aos consoles e retorna `allReady=false`. Teste a conectividade manualmente.

</details>

## Solução de problemas

| Sintoma ou erro | O que fazer |
| --- | --- |
| eNSP ausente ou diretório incorreto | Verifique se `command` aponta para o `python.exe` do ambiente virtual, se `ENSP_HOME` contém `eNSP_Client.exe` e se os laboratórios ficam separados do repositório. Recarregue o MCP e chame `ensp_status`. |
| `REVIEW_UNAVAILABLE` / `REVIEW_EXPIRED` | Verifique a área de trabalho interativa e o navegador padrão. A página expira em dez minutos. Se expirar ou for fechada sem aprovação, apresente a prévia e solicite outra revisão. |
| `PLAN_REQUIRED` / `PLAN_NOT_CONFIRMED` | Confira o caminho. Se faltar o plano, comece com `plan_reference`. Caso contrário, consulte a versão e a revisão com `task_status`. |
| `TASK_EXPIRED` / `TASK_BUSY` | Se o ID expirou, consulte o estado sem o `task_id` antigo. Siga o procedimento de retomada após reiniciar o servidor. Se a tarefa ou a área de trabalho estiver ocupada, aguarde o fim da operação. |
| `CONFIRMATION_REQUIRED` / `INVALID_STAGE` | Consulte `allowedActions` e `requiresUserConfirmation`. Identifique a operação que precisa de autorização e siga a etapa atual. |
| `TOPO_ALREADY_EXISTS` / `INVALID_TOPOLOGY` | Inspecione o projeto com `topo_inspect` e corrija os erros de `topo_validate` sem recriá-lo. |
| `WINDOW_NOT_READY` / `DEVICE_TIMEOUT` | Mantenha uma única janela do eNSP sem minimizar e feche os diálogos. Confira `failures` e o estado dos dispositivos antes de tentar novamente. |
| Erro 40 do eNSP ou switch sem console | Consulte os registros adicionados desde a inicialização. `Raw-mode is unavailable` indica possível conflito com o Hyper-V. Em switches, verifique conflitos entre os drivers WinPcap e Npcap. |
| `CONFIG_FAILED` / `RESULT_UNKNOWN` | Use `device_exec` para conferir quais comandos surtiram efeito. Evite reenviar o lote automaticamente. |
| `SAVE_FAILED` / `SAVE_UNCONFIRMED` | `applied=true` com `saved=false` indica que as alterações foram enviadas e falta confirmar o salvamento. Confira o dispositivo e use `device_save_config` se necessário. |
| `VERIFY_FAILED` | Examine `results` e `manualRequired`, corrija falhas, forneça os resultados manuais e repita os testes. |
| Registro danificado ao exportar | O registro separa tarefas e etapas de edição. É possível recuperar uma última linha truncada. Uma linha intermediária danificada bloqueia a exportação. Preserve o original e compare a linha indicada com uma cópia de segurança. |

## Desenvolvimento

Execute os testes na raiz do repositório.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Os testes usam diretórios temporários removidos automaticamente. Cobrem a retomada entre processos stdio, aprovação, numeração de interfaces, atribuição de endereços no relatório, novas tentativas de ping, paginação do console e diagnóstico de inicialização. Dispositivos, máquinas virtuais e interações com a área de trabalho são simulados. Verifique a compatibilidade na sua instalação do eNSP.

## Licença e aviso

Copyright © 2026 BovidJang. Distribuído sob a [licença MIT](LICENSE).

O ensp-labdesk é um projeto independente da comunidade, sem vínculo com a Huawei ou a equipe oficial do eNSP e sem autorização dessas organizações. Os nomes dos produtos pertencem aos respectivos titulares. Obtenha o eNSP, o VirtualBox e as imagens dos dispositivos separadamente de fontes legítimas e siga as licenças aplicáveis.
