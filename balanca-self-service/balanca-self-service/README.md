# Self-Service por Quilo

Programa simples para restaurante por quilo: lê o peso da balança **Toledo Prix 3 Fit** pela porta serial, calcula o valor pelo preço do quilo e imprime o ticket.

## O que ele faz

- Mostra o peso e o valor na tela, em letras grandes
- Imprime o ticket com **Enter** (ou F2), em impressora térmica de cupom ou comum
- Desconta o peso do prato, se você quiser
- Guarda todas as vendas do dia numa planilha (pasta `vendas`, abre no Excel)
- Relatório do dia com **F3**: pratos vendidos, quilos, faturamento e ticket médio
- Modo simulação para testar sem a balança

## Como instalar (Windows)

1. Instale o Python: <https://www.python.org/downloads/>. Na instalação, marque **"Add Python to PATH"**.
2. Baixe esta pasta e dê dois cliques em **`iniciar.bat`**. Na primeira vez ele instala o que precisa sozinho.
3. Para criar um atalho que abre como um programa normal, rode **`gerar_exe.bat`**. Ele cria o `SelfService.exe` na pasta `dist`.

## Primeira configuração

1. Com a balança ligada e o cabo encaixado, abra o programa. Ele procura a balança sozinho.
2. Aperte **F9** (Configurar) e preencha o nome do restaurante, o preço do quilo e, se quiser, o peso do prato.
3. Escolha a impressora e clique em **Imprimir teste**.

## Se a balança não for encontrada

- Confira se o cabo é o **RJ45 x DB9** próprio da Prix 3 Fit (cabo de internet comum não funciona).
- Na balança, a saída serial precisa estar no protocolo **Prt1** (protocolo Toledo). Veja no manual da 3 Fit, seção "Protocolo Prt1".
- A velocidade padrão é 2400 bps. Se a balança estiver configurada em outra, escolha em F9 ou use **Procurar balança automaticamente**.
- Para saber a porta: Gerenciador de Dispositivos → Portas (COM e LPT).

## Como funciona por dentro

O computador manda o caractere `ENQ` (05h) e a balança responde `STX` + 5 caracteres + `ETX`:

| Resposta | Significado |
|---|---|
| `01250` | peso estável: 1,250 kg |
| `IIIII` | peso instável |
| `NNNNN` | peso negativo |
| `SSSSS` | sobrecarga |

Só imprime com o peso estável.

## Arquivos

- `app.py`: a tela do programa
- `balanca.py`: comunicação com a balança
- `impressao.py`: montagem e impressão do ticket
- `config.json`: criado na primeira vez, guarda as configurações
- `vendas/AAAA-MM-DD.csv`: vendas de cada dia
- `testes/`: testes automáticos (`python -m unittest discover -s testes`)
