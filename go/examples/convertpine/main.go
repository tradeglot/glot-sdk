// Converts Pine Script to Glot and checks the result. No account needed.
//
//	go run ./examples/convertpine my-script.pine
package main

import (
	"context"
	"fmt"
	"log"
	"os"

	tradeglot "github.com/tradeglot/glot-sdk/go"
)

func main() {
	pine := "//@version=6\nindicator(\"EMA\")\nplot(ta.ema(close, 20))\n"
	if len(os.Args) > 1 {
		text, err := os.ReadFile(os.Args[1])
		if err != nil {
			log.Fatal(err)
		}
		pine = string(text)
	}
	ctx, client := context.Background(), tradeglot.New()
	result, err := client.GlotConvertPine(ctx, pine)
	if err != nil {
		log.Fatal(err)
	}
	fmt.Println(result.Glot)
	for _, i := range result.Items {
		fmt.Printf("Pine line %d: %s: %s\n", i.Line, i.Severity, i.Message)
	}
	check, err := client.GlotCheck(ctx, result.Glot)
	if err != nil {
		log.Fatal(err)
	}
	for _, d := range check.Diagnostics {
		fmt.Printf("%d:%d %s %s\n", d.Line, d.Column, d.Code, d.Message)
	}
	if check.OK {
		fmt.Println("The Glot source checks clean.")
	}
}
